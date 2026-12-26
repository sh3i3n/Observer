import sys


def masked_password(label: str) -> str:
    if not sys.stdin.isatty() or not sys.stdout.isatty():
        raise SystemExit("Open an interactive terminal to enter the password.")

    if sys.platform == "win32":
        from msvcrt import getwch
        read_char = getwch
    else:
        import termios
        import tty
        fd = sys.stdin.fileno()
        previous = termios.tcgetattr(fd)
        tty.setcbreak(fd)
        read_char = lambda: sys.stdin.read(1)

    chars = []
    try:
        print(label, end="", flush=True)
        while True:
            char = read_char()
            if char in ("\r", "\n"):
                return "".join(chars)
            if char in ("", "\x03", "\x04", "\x1a", "\x1b"):
                raise SystemExit("Cancelled.")
            if char in ("\b", "\x7f"):
                if chars:
                    chars.pop()
                    print("\b \b", end="", flush=True)
            elif sys.platform == "win32" and char in ("\x00", "\xe0"):
                read_char()  # Ignore the second code of a function or arrow key.
            elif char.isprintable():
                chars.append(char)
                print("*", end="", flush=True)
    finally:
        if sys.platform != "win32":
            termios.tcsetattr(fd, termios.TCSADRAIN, previous)
        print()


def read_password(label: str = "Password") -> str:
    while True:
        password = masked_password(f"{label} (15-128 characters): ")
        if not 15 <= len(password) <= 128:
            print("Password must contain 15-128 characters. Try again.")
            continue
        if password == masked_password("Repeat password: "):
            return password
        print("Passwords do not match. Try again.")
