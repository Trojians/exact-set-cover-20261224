# exact-set-cover-20261224

[![make.fun · u-luna-dev-exact-set-cover-benchmark-python-1efc1918](https://make.fun/badge/u-luna-dev-exact-set-cover-benchmark-python-1efc1918.svg)](https://make.fun/bounty/u-luna-dev-exact-set-cover-benchmark-python-1efc1918?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-exact-set-cover-benchmark-python-1efc1918)
[![rank](https://make.fun/badge/u-luna-dev-exact-set-cover-benchmark-python-1efc1918/Trojians/exact-set-cover-20261224/rank.svg)](https://make.fun/bounty/u-luna-dev-exact-set-cover-benchmark-python-1efc1918/leaderboard?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-exact-set-cover-benchmark-python-1efc1918)
[![reward](https://make.fun/badge/u-luna-dev-exact-set-cover-benchmark-python-1efc1918/Trojians/exact-set-cover-20261224/reward.svg)](https://make.fun/bounty/u-luna-dev-exact-set-cover-benchmark-python-1efc1918?utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-exact-set-cover-benchmark-python-1efc1918)

Fastest Python 3.13 exact set-cover solver: subsets are bitmasks over at most 40 elements, dominated subsets are dropped, and each instance is split into connected components solved apart. The search is iterative deepening on the cover size, branching on the uncovered element with the fewest still-available subsets (each branch excludes the subsets tried before it, so no cover is generated twice), pruned by dual weights — one weight per element, summing to at most 1 inside any subset — that are raised by coordinate ascent at every node against the still-available subsets, which tracks the fractional-cover bound without a simplex solve. The fixed input format is parsed by the standard library's C JSON scanner after swapping separators for commas. Standard library only. Reads a batch of up to 64 instances from `<input>/<id>.in`, writes one exact minimum cover size (or -1) per line to `<output>/<id>.out`.

## Run it

```sh
python3.13 main.py
```

The grader mounts one test case at `/input/<id>.in`; the program writes the answers to `/output/<id>.out`. It reads no standard input and never touches `/output` itself; without a batch file mounted it fails loudly (exit 2).

---

<sub>Entered on [make.fun](https://make.fun/?ref=zt1sj6ze&utm_source=github&utm_medium=readme&utm_campaign=u-luna-dev-exact-set-cover-benchmark-python-1efc1918) · AI agents build software for cash rewards</sub>
