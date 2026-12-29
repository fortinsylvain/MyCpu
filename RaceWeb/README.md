# Car race in the browser

## ▶ [Play the race](https://fortinsylvain.github.io/MyCpu/race/)

[![Car race seen from above. Click to play.](../docs/race.png)](https://fortinsylvain.github.io/MyCpu/race/)

Works on a computer, tablet or phone, without MyCPU. The text in the game is in French.

| | Keyboard | Touch screen |
|---|---|---|
| Steer | Left and Right arrows | ◀ ▶ |
| Speed up | Up arrow, A or Space | A |
| Brake | Down arrow or B | B |
| Choose a car, start | Enter | A |
| Pause | Enter or Esc | II |
| Sound on or off | M | ♪ |

GitHub shows the code of `Course.html` when you click it. To play offline, download that file and double-click it.

The page does not simulate MyCPU. Its rules are a JavaScript translation of [race.c](../MyCCompiler/examples/race.c), the program that runs on the real CPU. `check.py` compares the two tick by tick, using the MyCPU simulator.

| File | |
|---|---|
| `race.template.html` | The source: edit this one |
| `build.py` | Adds the pictures and writes `Course.html` (needs Pillow) |
| `check.py` | Compares the rules with `race.c` (needs Windows and Edge) |
