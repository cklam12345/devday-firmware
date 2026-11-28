import argparse
import ast
from pathlib import Path
import unittest
from unittest.mock import Mock, patch

import dash_sync as sync
from windows_sync import launcher_source


class WindowsSyncTests(unittest.TestCase):
    def test_serial_read_preserves_next_response(self):
        port = Mock()
        stream = iter(bytes([b]) for b in b'first\nsecond\n')
        port.read.side_effect = lambda n: next(stream)
        self.assertEqual(sync.serial_read_line(port), 'first')
        self.assertEqual(sync.serial_read_line(port), 'second')

    def test_serial_write_handles_partial_writes(self):
        port = Mock()
        sent = bytearray()
        def write(chunk):
            sent.extend(chunk[:3])
            return len(chunk[:3])
        port.write.side_effect = write
        with patch.object(sync.time, 'sleep'):
            sync.serial_write_line(port, 'hello world')
        self.assertEqual(sent, b'hello world\n')

    def test_windows_ports_filter_bluetooth(self):
        ports = [argparse.Namespace(device='COM5', vid=None),
                 argparse.Namespace(device='COM10', vid=0x303A)]
        with patch.object(sync.sys, 'platform', 'win32'), \
             patch('serial.tools.list_ports.comports', return_value=ports):
            self.assertEqual(sync.list_serial_candidates(), ['COM10'])

    def test_retry_and_periodic_refresh(self):
        args = argparse.Namespace(port=None, push_existing=True)
        clock = [0]
        def sleep(_):
            clock[0] += 30
            if clock[0] > 930:
                raise KeyboardInterrupt
        with patch.object(sync, 'list_serial_candidates', return_value=['COM10']), \
             patch.object(sync, 'run_once', side_effect=[OSError('booting'), 0, 0]) as run, \
             patch.object(sync.time, 'monotonic', side_effect=lambda: clock[0]), \
             patch.object(sync.time, 'sleep', side_effect=sleep):
            with self.assertRaises(KeyboardInterrupt):
                sync.run_watch(args)
        self.assertEqual(run.call_count, 3)

    def test_launcher_keeps_arguments_as_data(self):
        command = ['python.exe', r'C:\A & B\dash_sync.py', '--pet', "a'b"]
        source = launcher_source(command, {'CODEX_BIN': r'C:\A & B\codex.exe'}, Path('state'))
        tree = ast.parse(source)
        assignment = next(n for n in tree.body if isinstance(n, ast.Assign)
                          and isinstance(n.targets[0], ast.Attribute)
                          and n.targets[0].attr == 'argv')
        self.assertEqual(ast.literal_eval(assignment.value), command[1:])


if __name__ == '__main__':
    unittest.main()
