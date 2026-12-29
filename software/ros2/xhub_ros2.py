"""ROS 2 direct USB node. Run instead of the Linux bridge or GUI."""
import sys
from pathlib import Path

sdk = str(Path(__file__).resolve().parents[1] / 'sdk')
if sdk not in sys.path:
    sys.path.insert(0, sdk)

import rclpy
from rclpy.node import Node
from can_msgs.msg import Frame
from std_msgs.msg import UInt8MultiArray
from xhub_sdk import XHub, CanFrame, SerialChunk, Ack


class XHubNode(Node):
    def __init__(self):
        super().__init__('xhub')
        self.can_pub = self.create_publisher(Frame, 'xhub/can/rx', 100)
        self.serial_pub = self.create_publisher(UInt8MultiArray, 'xhub/rs485/rx', 100)
        self.can_tx = self.declare_parameter('can_tx', False).value
        self.serial_tx = self.declare_parameter('rs485_tx', False).value
        if self.can_tx:
            self.create_subscription(Frame, 'xhub/can/tx', self.send_can, 10)
        if self.serial_tx:
            self.create_subscription(UInt8MultiArray, 'xhub/rs485/tx', self.send_serial, 10)
        self.create_timer(.002, self.poll)

    def send_can(self, m):
        if m.is_error or m.dlc > 8:
            self.get_logger().warning('Rejected unsupported CAN frame')
            return
        try:
            self.hub.send_can(m.id, b'' if m.is_rtr else bytes(m.data[:m.dlc]),
                              extended=m.is_extended, remote=m.is_rtr, dlc=m.dlc)
        except ValueError as exc:
            self.get_logger().warning(str(exc))

    def send_serial(self, m):
        if not 1 <= len(m.data) <= 256:
            self.get_logger().warning('Expected 1..256 bytes')
            return
        self.hub.write_rs485(bytes(m.data))

    def poll(self):
        for _ in range(128):
            e = self.hub.recv(0)
            if e is None:
                return
            if isinstance(e, CanFrame):
                m = Frame()
                m.header.stamp = self.get_clock().now().to_msg()
                m.header.frame_id = 'xhub_can'
                m.id, m.is_extended, m.is_rtr, m.dlc = e.arbitration_id, e.extended, e.remote, e.dlc
                m.data = list(e.data.ljust(8, b'\0'))
                self.can_pub.publish(m)
            elif isinstance(e, SerialChunk):
                self.serial_pub.publish(UInt8MultiArray(data=list(e.data)))
            elif isinstance(e, Ack) and not e.queued:
                self.get_logger().warning(e.bus+' TX rejected by firmware')


def main():
    rclpy.init()
    node = XHubNode()
    try:
        with XHub(allow_tx=node.can_tx or node.serial_tx) as node.hub:
            rclpy.spin(node)
    except KeyboardInterrupt:
        pass
    finally:
        node.destroy_node()
        if rclpy.ok():
            rclpy.shutdown()


if __name__ == '__main__':
    main()
