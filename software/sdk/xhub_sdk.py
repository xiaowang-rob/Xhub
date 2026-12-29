"""XHub PC API. One USB owner, typed CAN, raw RS485 and board acknowledgments."""
from dataclasses import dataclass
from queue import Empty, Full
import struct
import threading
import time
import xhub_caps as caps
from xhub_link import Link
from xhub_config import BusConfig, config_packet, config_reply
from xhub_probe import can_payload, can_tx, rs485_tx, frame


@dataclass(frozen=True)
class CanFrame:
    timestamp: float
    arbitration_id: int
    data: bytes
    dlc: int
    extended: bool = False
    remote: bool = False


@dataclass(frozen=True)
class SerialChunk:
    timestamp: float
    data: bytes


@dataclass(frozen=True)
class Ack:
    timestamp: float
    bus: str
    queued: bool


@dataclass(frozen=True)
class CanQueue:
    timestamp: float
    accepted: int
    completed: int
    rejected: int
    failed: int
    rx_dropped: int
    pending: int
    capacity: int
    peak: int
    mailboxes: int

    @property
    def free(self):
        return self.capacity-self.pending


@dataclass(frozen=True)
class CanRxStats:
    timestamp: float
    buffered: int
    dropped: int
    hw_overruns: int
    depth: int
    capacity: int
    peak: int


@dataclass(frozen=True)
class Rs485Diagnostics:
    timestamp: float
    wraps: int
    overflow_events: int
    overwritten_bytes: int
    peak_unread: int
    tx_rejected_bytes: int
    tx_free: int


@dataclass(frozen=True)
class CanPeriodic:
    timestamp: float
    op: int
    status: int
    period_us: int
    token: int
    submitted: int
    completed: int
    skipped: int
    active: bool
    pending: bool
    reason: int


def _can_bytes(data):
    if isinstance(data, int):
        raise ValueError("Expected CAN payload bytes, not an integer length")
    return bytes(data)


def periodic_packet(op, token=0, *, arbitration_id=None, data=b'', period_us=None,
                        extended=False, remote=False, dlc=None):
    """Build an S20 command. A control token is a session tag, not authentication."""
    if type(op) is not int or not 0 <= op <= 4:
        raise ValueError("Invalid operation")
    if type(token) is not int or not 0 <= token <= 0xffffffff or bool(token) != bool(op):
        raise ValueError("Invalid session tag")
    payload = bytes([op])
    if op:
        payload += struct.pack('<I', token)
    if op in (1, 2):
        if type(period_us) is not int or not 200 <= period_us <= 60000:
            raise ValueError("Expected 200..60000 us")
        body = can_payload(arbitration_id, data, extended=extended, remote=remote, dlc=dlc)
        if extended or remote:
            payload = bytes([op | 0x80]) + payload[1:]
        payload += struct.pack('<H', period_us) + body
    elif arbitration_id is not None or period_us is not None or data or extended or remote or dlc is not None:
        raise ValueError("Unexpected frame fields")
    return frame(14, payload)


@dataclass(frozen=True)
class TypeCStatus:
    """Upstream CC advertisement. No current sensor or PD negotiation."""
    timestamp: float
    out1: int  # PC12 = U7.7
    out2: int  # PD2 = U7.8
    external_enabled: bool
    external_fault: bool

    @property
    def advertisement(self):
        return ('3 A', '1.5 A', 'default', 'unattached')[self.out1 * 2 + self.out2]


def parse_event(t, cmd, payload):
    if cmd == 0x8f:
        if len(payload) != 1 or payload[0] & 0xf0:
            raise ValueError('Invalid Type-C status')
        raw = payload[0]
        return TypeCStatus(t, (raw >> 1) & 1, raw & 1, bool(raw & 4), bool(raw & 8))
    if cmd == 0x8e:
        if len(payload) != 24:
            raise ValueError('Invalid periodic reply size')
        op, status, period, token, submitted, completed, skipped, flags = struct.unpack('<BBH5I', payload)
        if status > 3 or flags & ~0x303 or (flags & 1 and (not token or not 200 <= period <= 60000)):
            raise ValueError('Invalid periodic state')
        return CanPeriodic(t, op, status, period, token, submitted, completed, skipped,
                           bool(flags & 1), bool(flags & 2), flags >> 8)
    if cmd == 0x8d:
        if len(payload)!=24:
            raise ValueError("Invalid RS485 diagnostics")
        return Rs485Diagnostics(t,*struct.unpack('<6I',payload))
    if cmd == 0x8c:
        if len(payload)!=20:
            raise ValueError("Invalid CAN RX response")
        rx=CanRxStats(t,*struct.unpack('<3I3H2x',payload))
        if not rx.capacity or not rx.depth<=rx.peak<=rx.capacity:
            raise ValueError("Invalid CAN RX depth")
        return rx
    if cmd == 0x8b:
        if len(payload)!=24:
            raise ValueError("Invalid CAN queue response")
        q=CanQueue(t,*struct.unpack('<5I4B',payload))
        if not (0<=q.mailboxes<=min(3,q.pending) and q.pending<=q.peak<=q.capacity and q.capacity):
            raise ValueError("Invalid CAN queue depth")
        if (q.accepted-q.completed-q.failed)&0xffffffff != q.pending:
            raise ValueError("Inconsistent CAN counters")
        return q
    if cmd == 0x8a:
        return config_reply(t, payload)
    if cmd == 0x90:
        return SerialChunk(t, bytes(payload))
    if cmd in (0x85, 0x86):
        if payload not in (b'\x00', b'\x01'):
            raise ValueError('Invalid TX acknowledgment')
        return Ack(t, 'can' if cmd == 0x86 else 'rs485', bool(payload[0]))
    if cmd != 0x91:
        return None
    if len(payload) < 6:
        raise ValueError('Short CAN header')
    flags, ident, dlc = struct.unpack_from('<BIB', payload)
    ext, remote = bool(flags & 1), bool(flags & 2)
    if flags > 3 or ident > (0x1fffffff if ext else 0x7ff) or dlc > 8:
        raise ValueError('Invalid classic CAN fields')
    if len(payload) != 6 + (0 if remote else dlc):
        raise ValueError('CAN data length mismatch')
    return CanFrame(t, ident, bytes(payload[6:]), dlc, ext, remote)


class XHub:
    """Use as a context manager. send methods enqueue locally, recv reports board ACKs."""
    def __init__(self, *, allow_tx=False, transport="sync"):
        self.allow_tx = allow_tx
        self._request_busy = False
        if transport == "sync":
            self.link = Link(poll_ms=3)
        elif transport == "async":
            try:
                from xhub_async import AsyncLink
            except ModuleNotFoundError as exc:
                if exc.name != "usb1":
                    raise
                raise RuntimeError("Install libusb1 for async USB") from exc
            self.link = AsyncLink()
        else:
            raise ValueError("transport must be sync or async")
        self.worker = threading.Thread(target=self.link.worker, daemon=True)

    def __enter__(self):
        self.worker.start()
        deadline = time.perf_counter() + 4
        while not self.link.online:
            if not self.worker.is_alive() or time.perf_counter() > deadline:
                self.close()
                raise ConnectionError(self.link.error or 'USB handshake timed out')
            time.sleep(.01)
        return self

    def close(self):
        self.link.stop.set()
        if self.worker.ident is not None:
            self.worker.join(timeout=2)

    def __exit__(self, *_):
        self.close()

    def health(self):
        l=self.link
        return dict(online=l.online, crc_or_length_errors=l.invalid, host_drops=l.drops,
                    rx_backlog=l.events.qsize(), rx_high_water=l.rx_high_water,
                    tx_backlog=l.send.qsize(), tx_expired=l.expired, tx_usb_completed=l.tx_usb_completed,
                    tx_ack_count=l.acks, tx_rejected=l.rejected)

    def _enqueue(self, packet, ttl):
        if not self.allow_tx:
            raise PermissionError('Monitor only. Set allow_tx=True to transmit.')
        if not self.link.online or self.link.stop.is_set():
            raise ConnectionError(self.link.error or 'Not connected')
        if ttl is not None:
            import math
            if not math.isfinite(ttl) or ttl<=0:
                raise ValueError('ttl must be positive seconds')
            packet=(time.perf_counter()+ttl,packet)
        try:
            self.link.send.put_nowait(packet)
        except Full as exc:
            raise BufferError('USB TX queue full') from exc

    def configure(self, bus=None, rate=None, fmt='8N1'):
        """No arguments queries both buses. recv() returns a BusConfig event."""
        if self.link.usb_revision not in caps.CONFIG:
            raise RuntimeError('需要 S3-dev1 固件')
        if bus=='rs485' and isinstance(rate,int) and rate>2000000 and self.link.usb_revision not in caps.HIGH_BAUD:
            raise RuntimeError('Above 2 Mbps requires S14-dev1')
        packet = config_packet(bus, rate, fmt)
        if bus is None:
            self.link.send.put_nowait(packet)
        else:
            self._enqueue(packet, 1.0)

    def typec_status(self):
        """Queue a read-only query. Use recv() to obtain TypeCStatus."""
        if self.link.usb_revision not in caps.TYPEC:
            raise RuntimeError('Type-C status requires v1.2.1 firmware')
        self.link.send.put_nowait(frame(15))

    def rs485_diagnostics(self):
        """Request a DMA/queue snapshot and read it via recv()."""
        if self.link.usb_revision not in caps.DIAGNOSTICS:
            raise RuntimeError('RS485 diagnostics require S17-dev1')
        self.link.send.put_nowait(frame(13))

    def can_rx_stats(self):
        """Request the CAN RX queue snapshot and observed hardware overrun count."""
        if self.link.usb_revision not in caps.RX_STATS:
            raise RuntimeError('CAN receive telemetry requires S5-dev1')
        self.link.send.put_nowait(frame(12))

    def can_periodic(self, op, token=0, *, arbitration_id=None, data=b'', period_us=None,
                        extended=False, remote=False, dlc=None):
        """S20: 0=query, 1=start, 2=update, 3=renew, 4=stop.
        Use a new nonzero uint32 tag on start. Consume CanPeriodic via recv().
        Renew every 100 ms after a successful response. Timeout is 500 ms.
        No automatic renew or re-arm. Stop explicitly before closing.
        """
        if self.link.usb_revision not in caps.PERIODIC:
            raise RuntimeError('Hardware timer requires S20-dev1')
        caps.require_can(self.link.usb_revision, extended, remote)
        packet = periodic_packet(op, token, arbitration_id=arbitration_id, data=data, period_us=period_us,
                                 extended=extended, remote=remote, dlc=dlc)
        if op == 0:
            self.link.send.put_nowait(packet)
        else:
            self._enqueue(packet, .1)


    def can_queue(self):
        """Request a CanQueue snapshot. Read it with recv()."""
        if self.link.usb_revision not in caps.QUEUE_STATS:
            raise RuntimeError('CAN queue requires S4-dev1')
        self.link.send.put_nowait(frame(11))

    def send_can_stream(self, frames, *, extended=False, depth=4, batch_size=8, timeout=1.0, on_event=None):
        """Exclusive TX/RX owner. (id,data) iterable; return final hardware counters.
        Non-TX events go to on_event. Reject, failure or ambiguous outcome stops
        the stream without replay. Timeout is per response group.
        Tuples follow extended. CanFrame entries carry their own flags and DLC.
        depth caps outstanding CAN frames. batch_size caps frames pulled
        from the iterator per USB write. Use 1 for a paced producer to
        submit each sample before waiting for the next one.
        """
        import math
        if not self.allow_tx:
            raise PermissionError('Monitor only')
        if not isinstance(depth,int) or not 1<=depth<=16 or not math.isfinite(timeout) or timeout<=0:
            raise ValueError('Invalid depth or timeout')
        if type(batch_size) is not int or not 1<=batch_size<=8:
            raise ValueError('batch_size must be an integer from 1 to 8')
        if not callable(on_event):
            raise ValueError('Supply on_event for incoming frames during streaming')
        def snapshot(n):
            end=time.perf_counter()+timeout
            while True:
                left=end-time.perf_counter()
                if left<=0:raise TimeoutError('CAN queue response timeout')
                event=self.recv(left)
                if event is None:raise TimeoutError('CAN queue response timeout')
                if isinstance(event,CanQueue):
                    if n:raise RuntimeError('Missing ACK')
                    return event
                if isinstance(event,Ack) and event.bus=='can':
                    if not n or not event.queued:raise RuntimeError('Unexpected or rejected CAN ACK')
                    n-=1
                else:on_event(event)
        caps.require_can(self.link.usb_revision, extended, False)
        self.can_queue()
        base=q=snapshot(0)
        if q.pending:raise BufferError('CAN queue not idle')
        frames=iter(frames)
        done=False
        count=0
        while not done or q.pending:
            batch=[]
            for _ in range(min(depth-q.pending,batch_size) if not done else 0):
                try:item=next(frames)
                except StopIteration:
                    done=True
                    break
                if isinstance(item, CanFrame):
                    caps.require_can(self.link.usb_revision, item.extended, item.remote)
                    batch.append(can_tx(item.arbitration_id, item.data, extended=item.extended,
                                        remote=item.remote, dlc=item.dlc))
                else:
                    ident, data = item
                    batch.append(can_tx(ident, _can_bytes(data), extended=extended))
            if not batch and not q.pending:break
            self._enqueue(b''.join(batch)+frame(11),timeout)
            count+=len(batch)
            q=snapshot(len(batch))
            if q.failed!=base.failed or q.rejected!=base.rejected or q.accepted!=(base.accepted+count)&0xffffffff:
                raise RuntimeError('CAN transmission failed or concurrent sender detected')
        return q

    def request_can(self, arbitration_id, data, *, match, on_event, timeout=0.05,
                    extended=False, remote=False, dlc=None):
        """Exclusive owner. Wait for both board acceptance and a correlated CAN reply.

        match(frame) must verify the peer ID and a fresh transaction token.
        Unrelated events go to on_event. Do not issue CAN writes in callbacks.
        After ambiguous failure reopen the link and reconcile state before reuse.
        The timeout is in seconds. No automatic retries or cancellation on the bus.
        """
        import math
        if not callable(match) or not callable(on_event):
            raise TypeError('Supply match and on_event callbacks')
        if isinstance(timeout, bool) or not math.isfinite(timeout) or timeout <= 0:
            raise ValueError('Expected positive finite timeout')
        if self._request_busy:
            raise RuntimeError('Outstanding or uncertain CAN request')
        caps.require_can(self.link.usb_revision, extended, remote)
        packet = can_tx(arbitration_id, _can_bytes(data), extended=extended, remote=remote, dlc=dlc)
        start = time.perf_counter()
        deadline = start + timeout
        self._enqueue(packet, timeout)
        self._request_busy = True
        accepted = False
        reply = None
        while True:
            left = deadline - time.perf_counter()
            event = self.recv(left) if left > 0 else None
            if event is None or time.perf_counter() > deadline:
                raise TimeoutError('CAN request outcome uncertain')
            if isinstance(event, Ack) and event.bus == 'can':
                if event.timestamp < start or accepted or not event.queued:
                    raise RuntimeError('Unexpected or rejected CAN ACK')
                accepted = True
            elif isinstance(event, CanFrame) and event.timestamp >= start and match(event):
                if reply is not None:
                    raise RuntimeError('Duplicate CAN reply')
                reply = event
            else:
                on_event(event)
            if accepted and reply is not None:
                if time.perf_counter() > deadline:
                    raise TimeoutError('CAN reply processed too late')
                self._request_busy = False
                return reply


    def send_can(self, arbitration_id, data, *, ttl=None, extended=False, remote=False, dlc=None):
        """Classic CAN. Select extended explicitly even for low IDs. RTR requires empty data."""
        caps.require_can(self.link.usb_revision, extended, remote)
        self._enqueue(can_tx(arbitration_id, _can_bytes(data), extended=extended, remote=remote, dlc=dlc), ttl)

    def write_rs485(self, data, *, ttl=None):
        self._enqueue(rs485_tx(bytes(data)), ttl)

    def write_rs485_batch(self, data, *, ttl=None):
        """Queue 1..996 bytes as one USB write, returning the expected ACK count.

        S17 only. Each chunk has its own admission ACK, not a wire completion.
        A partially accepted batch must not be replayed. The caller owns
        half-duplex direction and pacing. No continuous wire timing guarantee.
        """
        if not self.allow_tx:
            raise PermissionError("Monitor only")
        if self.link.usb_revision not in caps.DIAGNOSTICS:
            raise RuntimeError("Batching requires S17-dev1")
        data = memoryview(data)
        if not 1 <= data.nbytes <= 996:
            raise ValueError("Expected 1..996 bytes")
        payload = data.tobytes()
        # 249 + 7 bytes framing occupies four 64-byte USB FS packets.
        packets = [rs485_tx(payload[i:i+249]) for i in range(0, len(payload), 249)]
        self._enqueue(b''.join(packets), ttl)
        return len(packets)

    def recv_many(self, limit=256, *, timeout=1.0):
        """Wait only for the first event, then drain queued events in wire order.

        Includes ACKs, serial and diagnostic events. Use one reader per link.
        A zero timeout polls once. Does not wait to fill a batch.
        """
        import math
        if type(limit) is not int or not 1<=limit<=32768:
            raise ValueError('limit must be an integer from 1 to 32768')
        if not math.isfinite(timeout) or timeout<0:
            raise ValueError('Expected non-negative finite timeout')
        first=self.recv(timeout)
        if first is None:return []
        events=[first]
        for _ in range(limit-1):
            try:raw=self.link.events.get_nowait()
            except Empty:break
            item=parse_event(*raw)
            if item is not None:events.append(item)
        return events

    def recv(self, timeout=1.0):
        deadline = time.perf_counter() + timeout
        while True:
            if not self.link.online or self.link.stop.is_set():
                raise ConnectionError(self.link.error or 'Disconnected')
            try:
                raw = self.link.events.get(timeout=max(0, deadline-time.perf_counter()))
            except Empty:
                if not self.link.online:
                    raise ConnectionError(self.link.error or 'Disconnected')
                return None
            event = parse_event(*raw)
            if event is not None:
                return event
            if time.perf_counter() >= deadline:
                return None
