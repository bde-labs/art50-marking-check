"""Command-line interface."""
import sys
from pathlib import Path
from typing import TextIO
from . import InputError, check_plan_bytes

USAGE = "Usage: python3 -B -m art50_marking_check <file> --today YYYY-MM-DD\n"


def main(argv: list[str] | None = None, stdout: TextIO | None = None, stderr: TextIO | None = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    stdout = sys.stdout if stdout is None else stdout
    stderr = sys.stderr if stderr is None else stderr
    if args in (["-h"], ["--help"]):
        stdout.write(USAGE)
        return 0
    try:
        path = None
        today = None
        i = 0
        while i < len(args):
            arg = args[i]
            if arg == "--today" or arg.startswith("--today="):
                if today is not None:
                    raise InputError("Duplicate --today option")
                if arg == "--today":
                    i += 1
                    if i >= len(args) or args[i].startswith("-"):
                        raise InputError("Missing --today value")
                    today = args[i]
                else:
                    today = arg[len("--today="):]
                if not today:
                    raise InputError("Missing --today value")
            elif arg.startswith("-"):
                raise InputError("Unknown option")
            elif path is None:
                path = arg
            else:
                raise InputError("Extra positional argument")
            i += 1
        if path is None or today is None:
            raise InputError("A file and --today are required")
        code, lines = check_plan_bytes(Path(path).read_bytes(), today)
    except (InputError, OSError) as exc:
        stderr.write("Error: " + str(exc).replace("\n", " ").replace("\r", " ") + "\n")
        return 2
    for line in lines:
        stdout.write(line + "\n")
    return code


if __name__ == "__main__":
    sys.exit(main())
