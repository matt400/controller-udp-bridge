"""Receiver: the output of schtasks / icacls comes in the console code page and must never fail to decode.

On a Polish Windows "został" is cp852 while text=True decodes cp1250: the byte 0x88 has no character there, so creating the
autostart task failed in Python although Windows had created it.
    python3 tests/test_console_output_encoding.py receiver"""
import os, sys
sys.path.insert(0, os.path.dirname(__file__))
from rxenv import *
from chk import check, fails
import rx_autostart as A
import rx_winapi

check(("oem" if sys.platform == "win32" else "utf-8") == rx_winapi.CONSOLE_ENCODING, "the console code page on Windows")
SAYS = "Zadanie zostało utworzone".encode("cp852")          # 0x88: undefined in cp1250 and not valid UTF-8 either
fake_tool = os.path.join(TMP, "schtasks")
with open(fake_tool, "w") as f:
    f.write(f"#!{sys.executable}\nimport sys\nsys.stdout.buffer.write({SAYS!r})\n")
os.chmod(fake_tool, 0o755)
rx_winapi.system_exe = lambda name: fake_tool
check(A.create_task("C:\\Py\\pythonw.exe", "rc.py") == (True, "Zadanie zosta\ufffdo utworzone"),
      "the task counts as created whatever the message looks like")
check(rx_winapi.harden_dir(TMP) == (True, ""), "securing the folder reads icacls the same way")
sys.exit(1 if fails else 0)
