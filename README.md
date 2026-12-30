# Jev vs SLMs

**Jev is an AI that doesn't write. It only picks from a list. I made it play chess against four small chatbots on my laptop.**

[![tests](https://github.com/StealthTensor/jev-vs-slm/actions/workflows/tests.yml/badge.svg)](https://github.com/StealthTensor/jev-vs-slm/actions/workflows/tests.yml)

<p align="center"><img src="docs/img/demo.gif" alt="Jev plays White against Qwen3.5 4B, takes its queen and checkmates it on move 9" width="400"></p>
<p align="center"><sub>A real game. The percentages are Jev's, the quotes are Qwen's own.</sub></p>

This is part 1. In [part 2](https://github.com/StealthTensor/beat-jev) I trained a small chess model of my own in one night, and it won 12 of 12 games against Jev.

## The short version

- **On its own, nobody here is good at chess.** Told only what each move does, Jev and all four small models blunder on more than half their moves. Random moves do about the same.
- **One more line per move changes that.** A short script adds what the opponent can do next. On 200 test positions, Jev's blunders drop by more than half, and it ends up ahead of all four small models.
- **Most of that gain belongs to the script.** A few lines of code that follow the same warnings, with no AI at all, do about as well as Jev. Better information did more than a better model.

## One more line

Qwen lost its queen in the game above. This is all it was told about that move:

> queen from d8 to d7

This is the same move with the extra line:

> queen from d8 to d7; **the opponent can then win your queen on d7**

Asked again, Qwen still gives its queen away without the line, and moves a bishop instead with it. Three tries each way gave the same answers, as they should: it always takes its most likely answer (temperature 0).

<p align="center"><img src="docs/img/why.png" alt="The position where Qwen lost its queen, with the words it was given and the line that was added" width="420"></p>

## Results

### 200 positions, one move each

Stockfish says how much winning chance each move throws away compared with the best one, from 0 to 100. A **blunder** throws away 15 points or more. The ranges are 95% intervals.

<!-- scores -->
| Player | Blunders, plain | Blunders, one more line | Winning chance lost per move, plain | Winning chance lost, one more line |
|---|---:|---:|---:|---:|
| **Jev (latest)** | 53% | 23% | 23.1 (20.1 to 26.1) | 9.0 (7.4 to 10.5) |
| **Qwen3.5 4B** | 58% | 37% | 25.4 (22.5 to 28.4) | 15.6 (13.3 to 18.1) |
| **Gemma 4 E2B** | 52% | 33% | 21.9 (19.1 to 24.7) | 14.3 (12.0 to 16.6) |
| **Llama 3.2 3B** | 51% | 43% | 21.2 (18.7 to 23.9) | 16.9 (14.5 to 19.4) |
| **LFM3 1.7B** | 60% | 56% | 24.3 (21.6 to 27.2) | 23.1 (20.4 to 25.8) |
| *Script: biggest capture that the extra line calls safe* |  | 22% |  | 10.1 (8.6 to 11.6) |
| *Script: biggest capture* | 51% |  | 21.9 (19.3 to 24.6) |  |
| *Random moves* | 59% |  | 24.1 (22.3 to 25.9) |  |

Jev 1.13, tried first, scored 54% with the plain question and 23% with one more line. Its free quota ran out with 136 of the 200 positions scored with one more line.
<!-- /scores -->

### Matches

Each small model plays both colours from the same three openings, with the plain question. The film above shows one of Jev's wins, not a typical game.

<!-- matches -->
| Opponent | Games | Jev won | Drawn | Jev lost |
|---|---:|---:|---:|---:|
| Qwen3.5 4B | 6 | 1 | 5 | 0 |
| Gemma 4 E2B | 6 | 0 | 5 | 1 |
| Llama 3.2 3B | 6 | 3 | 3 | 0 |
| LFM3 1.7B | 6 | 0 | 6 | 0 |
| **All** | **24** | **4** | **19** | **1** |

Jev played as `jev-latest:free`. 18 of the 19 draws were the same position three times. In 10 of those, Jev had at least an 85% chance of winning when it started going in circles. Nobody had told either side that it was repeating moves.
<!-- /matches -->

## How it works

```mermaid
flowchart LR
  P[Position] --> D["Same words for everyone:<br>the board, and every legal move"]
  S["Script: what can the<br>opponent do next?"] -. "one more line" .-> D
  D --> J["Jev<br>a percentage per move"]
  D --> M["Small model<br>writes a move"]
  J --> G[Game]
  M --> G
  G --> F["Stockfish<br>only judges"]
```

- **Same words.** Jev and the small models get the same description and the same list of legal moves ([`arena/position.py`](arena/position.py)).
- **Same freedom.** Jev can only pick from the list. A small model may first write anything. If that isn't a legal move it is counted, and the model must then pick from the list.
- **The extra line is code, not AI.** It looks one move ahead for pieces that can be won, trades and checkmate, and says when a move repeats an earlier position. It is `_warnings` in [`arena/position.py`](arena/position.py).
- **Stockfish 19 only judges.** It never plays in a match and never helps a player. It did help to make the 200 test positions: they come from games where it played both sides and about one move in three was random ([`scripts/make_positions.py`](scripts/make_positions.py)).

## What this does not show

- **Not a rating.** The 200 positions are undecided moments from those sloppy games, full of hanging pieces, which is hard on models that grab whatever they can. Calm positions would score differently.
- **Few matches.** They are enough to see the pattern, not to rank the models.
- **One setup.** The small models run as 4-bit files on a 6 GB laptop graphics card, and answer without thinking first. Jev runs on a hosted service, through free access.
- **More than one Jev.** The free services offer different versions, so scores are kept apart by version, and every saved game records which one played.
- **The extra line is simple.** It looks one move ahead and counts pieces. It doesn't see longer tactics, and it can be wrong when a piece is attacked and defended several times.

## Others who tried this

I am not the first to put Jev in front of a chessboard. [eriestra/jev-chess](https://github.com/eriestra/jev-chess) graded it on 559 positions from human games and also found it about level with random moves when it is only told what each move does. [wondertwins/jev-benchmark](https://github.com/wondertwins/jev-benchmark) and [DevItaliya22/jev-chess](https://github.com/DevItaliya22/jev-chess) are worth a look too. What this project adds is the small models, the matches against them, and the extra line.

## Run it

To watch the 24 saved games you only need [uv](https://docs.astral.sh/uv/). No models, no key:

```bash
git clone https://github.com/StealthTensor/jev-vs-slm && cd jev-vs-slm
uv run python server.py       # then open http://127.0.0.1:8123
```

What the small models say is their own trash talk, left as written except for one insult that was removed.

<p align="center"><img src="docs/img/page.png" alt="The page: Jev's percentages on the left, the board in the middle, the small model's words on the right" width="820"></p>

The page also runs live matches and lets you play against Jev. Live matches need Linux on x86-64 and the small models, about 9 GB:

```bash
scripts/setup.sh              # once: llama.cpp, Stockfish and the four small models
```

I built it on a laptop with a 6 GB graphics card. Filming a game also needs ffmpeg.

Jev works without a key on a free service with a small quota. Settings are read from the environment:

| Variable | Meaning |
|---|---|
| `JEV_API_KEY` | Your key. Keep it out of this folder. |
| `JEV_URL`, `JEV_MODEL` | Another service with the same API, or another version of Jev |
| `JEV_PER_MINUTE` | Stay within this many calls a minute |
| `JEV_VS_SLM_HOME` | Where the downloads go (default `~/.local/share/jev-vs-slm`) |

```bash
uv run pytest                                                # no downloads or keys needed
uv run python -m scripts.quality jev --style facts           # score a player ("described" is the plain question)
uv run python -m scripts.tournament qwen --style described   # play matches
uv run python -m scripts.lesson GAME_ID                      # ask a small model its worst move again, with the extra line
uv run --with playwright python -m scripts.record_clip GAME_ID clip.mp4   # film a saved game
uv run python -m scripts.update_readme                       # rewrite the tables above from results/
```

Answers are saved one by one, so any run can be stopped and picked up again.

## What is where

| Folder | |
|---|---|
| [`arena/`](arena) | The players, the words they are given, the match rules and the judge |
| [`scripts/`](scripts) | The experiments, the film maker and the set-up |
| [`web/`](web) | The page and the clip: plain JavaScript, no build step |
| [`results/`](results) | The 200 positions, every answer and every game. Don't train models on Jev's answers: [TypeSafe's terms](https://typesafe.ai/legal/mca) forbid it. |
| [`tests/`](tests) | Run on every push |

## Credits

Models: Jev by TypeSafe AI, Qwen3.5 4B by Alibaba, Gemma 4 E2B by Google, Llama 3.2 3B by Meta, LFM3 1.7B by Liquid AI. This project is not connected to any of them.

Chess rules by [python-chess](https://github.com/niklasf/python-chess), judging by [Stockfish](https://stockfishchess.org), local models on [llama.cpp](https://github.com/ggml-org/llama.cpp). Chess pieces by Colin M.L. Burnett (GPLv2+). Fonts: Instrument Sans and Departure Mono (SIL OFL, licences in [`web/fonts/`](web/fonts)).

The code is under the [GPL, version 3 or later](LICENSE), like python-chess.
