"""Play Tetris on MyCPU with the NES controller. The PC only displays the board."""
import tkinter as tk

import serial

import ram_tetris as tetris
from upload import upload

IMAGE = tetris.root / "opCodeAssembler/examples/RamNesTetris.bin"
HELP = ("Left / Right   Move      A / B   Rotate      Down   Lower",
        "Start   Pause / new game after game over",
        "Select + Start   Quit")


def main():
    with serial.Serial(None, 19200, timeout=2, write_timeout=2) as port:
        port.port = "COM4"
        port.dtr = port.rts = False
        port.open()
        port.reset_input_buffer()
        tetris.stop.unlink(missing_ok=True)
        upload(port, IMAGE.read_bytes())
        port.timeout = 6
        tetris.high_speed(port)
        port.timeout = 2
        win = tk.Tk()
        viewer = tetris.Viewer(win, port)
        viewer.mode = tetris.modes["m"]
        win.title("MyCPU | Tetris | NES controller")
        labels = [w for w in win.winfo_children() if isinstance(w, tk.Label)]
        for label, text in zip(labels[-3:], HELP):
            label.config(text=text)
        port.write(b"G")
        win.mainloop()
        tetris.stop.unlink(missing_ok=True)


if __name__ == "__main__":
    main()
