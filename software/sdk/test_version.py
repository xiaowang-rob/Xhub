import unittest
from pathlib import Path
import xhub_version as v

class VersionTests(unittest.TestCase):
    def test_v12(self):
        image=v.V['v12']
        self.assertIn('v1.2.0',v.label('0120',1))
        self.assertIn('未匹配',v.label('0120',2))
        v.check_named_image(Path(image['image']),image['bin_sha256'])
        with self.assertRaises(ValueError):
            v.check_named_image(Path(image['image']),v.V['bin_sha256'])

    def test_shared_bus_commands(self):
        from xhub_sdk import XHub
        packets=[]
        for revision in ('010d','010e','0120','0121','0122','010f','0123'):
            hub=XHub(allow_tx=True)
            hub.link.online=True
            hub.link.usb_revision=revision
            hub.can_periodic(0)
            hub.rs485_diagnostics()
            hub.configure('rs485',4000000)
            q=hub.link.send
            packets.append((q.get_nowait(),q.get_nowait(),q.get_nowait()[1]))
        self.assertEqual(packets,[packets[0]]*len(packets))

    def test_mapping(self):
        self.assertIn(v.V['rc2']['firmware'],v.label('0102',1))
        self.assertIn('v1.0.0',v.label('010d',1))
        self.assertIn('v1.0.1',v.label('010e',1))
        self.assertIn('S1-dev1',v.label('0103',1))
        self.assertIn('S1-dev2',v.label('0104',1))
        self.assertIn('S2-dev1',v.label('0105',1))
        self.assertIn('S2-dev2',v.label('0106',1))
        for values in [('0106',2),('0104',2),('0100',1),('0102',None),('0102',2)]:
            self.assertIn('未匹配',v.label(*values))

    def test_compatibility(self):
        self.assertEqual(v.compatibility('v1.2.3','v1.2.5'),'版本匹配')
        self.assertEqual(v.compatibility('v1.0.0','v1.2.5'),'向下兼容')
        self.assertEqual(v.compatibility('v1.2.0','v1.0.0'),'版本不兼容')
        self.assertEqual(v.compatibility('v1.20.0','v1.2.0'),'版本不兼容')
        with self.assertRaises(ValueError):
            v.family('v1.2')
        for board in v.BOARDS:
            self.assertEqual(v.family(board['firmware']),board['hardware'])
            self.assertEqual(board['image'],f"Xhub-Firmware-{board['firmware']}.bin")
            with self.assertRaises(ValueError):
                v.check_named_image(Path(board.get('legacy_image',board['image'])),'0'*64)

    def test_named_image(self):
        path=Path('XHub-V1.0-bridge-rc2.bin')
        v.check_named_image(path,v.V['rc2']['bin_sha256'])
        with self.assertRaises(ValueError):
            v.check_named_image(path,'0'*64)

        v.check_named_image(Path(v.V['image']),v.V['bin_sha256'])
        with self.assertRaises(ValueError):
            v.check_named_image(Path(v.V['image']),'0'*64)
