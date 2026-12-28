"""A real window in its own process for the capture tests: at the edge of the screen, never focused, one moving colour.

``python window_fixture.py <title> <rrggbb> <y>``: prints its handle, then draws until it is killed or reads a line
(``close`` destroys only the window, the process stays).
"""
import subprocess
import sys


class Window:
    def __init__(self, title, color, y=100):
        self.proc = subprocess.Popen([sys.executable, __file__, title, color, str(y)], stdin=subprocess.PIPE,
                                     stdout=subprocess.PIPE, text=True)
        self.hwnd = int(self.proc.stdout.readline(), 16)

    def close_window(self):
        self.proc.stdin.write("close\n")
        self.proc.stdin.flush()

    def kill(self):
        self.proc.kill()
        self.proc.wait(5)
        for pipe in (self.proc.stdin, self.proc.stdout):
            pipe.close()


def main(title, color, y):
    import threading
    import time
    import tkinter

    root = tkinter.Tk()
    root.withdraw()
    root.overrideredirect(True)
    root.title(title)
    # Windows draws nothing for a window that is fully outside, so two pixels stay at the screen's left edge
    import ctypes
    user = ctypes.windll.user32
    root.geometry("640x360+%d+%d" % (user.GetSystemMetrics(76) - 638, user.GetSystemMetrics(77) + int(y)))
    canvas = tkinter.Canvas(root, width=640, height=360, bg="#" + color, highlightthickness=0)
    canvas.pack()
    bar = canvas.create_rectangle(0, 170, 40, 190, fill="black", width=0)
    root.update_idletasks()
    # Listed like a normal window (not a tool window), but it never takes the focus
    # Layered: it paints all of itself, also the part outside the screen
    user.SetWindowLongW(int(root.wm_frame(), 16), -20, 0x08080000)
    user.SetLayeredWindowAttributes(int(root.wm_frame(), 16), 0, 255, 2)
    root.deiconify()
    root.update()
    closing = threading.Event()
    threading.Thread(target=lambda: (sys.stdin.readline(), closing.set()), daemon=True).start()

    def step(n=0):
        if closing.is_set():
            root.destroy()
            return
        canvas.coords(bar, n % 600, 170, n % 600 + 40, 190)
        root.after(30, step, n + 8)

    print(root.wm_frame(), flush=True)
    step()
    root.mainloop()
    time.sleep(60)


if __name__ == "__main__":
    main(*sys.argv[1:4])
