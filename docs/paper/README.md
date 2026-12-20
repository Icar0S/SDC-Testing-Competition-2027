# Tool paper: CurveCut at the ICST 2027 Tool Competition

First draft of the tool paper, started on 20 Dec 2026. It is due on
**20 Feb 2027**, with the camera-ready version on **28 Feb 2027** (AoE). These
are the dates of `competitions/2027.md`; the ICST website gives slightly
different ones, so check both before submitting.

To be part of the competition and its report, a tool needs a paper submitted
and presented at the conference (organizers' answer in the forum, see
[competition-rules.md](../competition-rules.md#the-forum-and-other-submissions)).

## Build

```bash
make paper     # writes docs/paper/build/main.pdf
```

The first run builds a Docker image, `curvecut-paper`: TeX Live 2026 (the
`medium` scheme, pinned by digest) plus IEEEtran, which that scheme lacks
([`Dockerfile`](Dockerfile)). It takes about 3.4 GB of disk, and needs the
internet once. Remove it with
`docker rmi curvecut-paper texlive/texlive:latest-medium`.

On Overleaf, upload `main.tex`, `pipeline.tex` and `references.bib`; Overleaf
has IEEEtran.

| File | What |
|---|---|
| [`main.tex`](main.tex) | The paper. A comment above each paragraph says where its numbers come from |
| [`pipeline.tex`](pipeline.tex) | Fig. 1, CurveCut's pipeline, in TikZ (vector, as IEEE asks) |
| [`references.bib`](references.bib) | The references, all checked (see below) |
| [`Dockerfile`](Dockerfile) | The TeX Live image of `make paper` |

`build/` holds the PDF and LaTeX's auxiliary files; git ignores it.

## Configuration

| Item | Choice | Why |
|---|---|---|
| Venue | ICST 2027 tool competition, self-driving car testing track | `competitions/2027.md` |
| Template | IEEEtran V1.8b, `conference`, two columns | ICST is an IEEE conference. Neither `2027.md` nor the forum names a template |
| Title | "CurveCut at the ICST 2027 Tool Competition – Self-Driving Car Testing Track" | The form of the 2025 and 2026 participants' papers |
| Length | **To confirm.** The draft has about 2.5 pages | No limit is published yet. In IEEE Xplore, the participants' papers of 2025 and 2026 have **2 pages** each (for example pp. 805–806 in 2025 and 507–508 in 2026); the organizers' reports have 4 |
| Language | English | |
| Citations | IEEE numeric (`IEEEtran.bst`) | |
| AI assistants | Allowed, disclosed as in ICST 2027's research track | Forum, discussion #67 |

**If the limit is 2 pages,** cut about half a page, in this order:
1. merge *Limitations* into *Evaluation*, and make *Availability* one sentence;
2. drop the two related test-selection papers ([8], [9]) and the BeamNG.tech
   reference;
3. shorten *Per-Point Inputs* to two sentences;
4. lower Fig. 1 to two lines of text per box.

## Where the numbers come from

The paper repeats the repository's measured results; it adds none. When a
number changes, change it in these files first, then in the paper.

| In the paper | Source |
|---|---|
| The task, the OOB rule, the dataset (866 tests, 197 points, 299 failing) | [competition-rules.md](../competition-rules.md) |
| The training data (30,628 roads, 34 collections, no shared road shape) | [experiments/README.md](../../experiments/README.md), Path 4 (*The data*) and Path 8 |
| The networks (64 channels, 5 blocks, dilations 1 to 16, ±62 points, 2.4 MB) | experiments/README.md, Path 8 (*The model*, *Shipped: `conv_hazard`*) |
| The campaign model (446 roads, 10.8 % against 2.9 %; weights 0.69, 0.60, 0.31) | experiments/README.md, Path 9 (Results 2 and 3) |
| Table I and the 10-seed results (80.35 %, 79.45–80.72 %, 26.8 and 17.0, p = 0.17) | [status-and-roadmap.md](../status-and-roadmap.md), section 3, and experiments/README.md, Path 9, Result 3 |
| The 20 Frenetic campaigns (−0.07 points) | experiments/README.md, Path 9, Result 4 |
| The official evaluator (81.1 %, 206 of 277, about 19 s, 18.5 ms) | status-and-roadmap.md, *Strategies and results*, and the official run on `ghcr.io/icar0s/curvecut:v1.2.0` (20 Dec) |
| Errors with one seed (94 and 76), simulator agreement (95.3 %) | status-and-roadmap.md, *In short* and fact 19 |

The paper names the variants by what they are; in the repository they are
strategies: *local model only* is `speed_hazard`, *networks only* is
`conv_hazard`, and *CurveCut* is `conv_stack`, the image's default.

## References

All 15 were checked on 20 Dec 2026:
- **The entries with a DOI:** against Crossref (title, authors, venue, pages, year).
- **The TCN preprint:** against the arXiv API.
- **The three web pages (gRPC, BeamNG.tech, the competition repository) and our repository's URL in the text:** they open, and the titles match.

Five are the ones the call cites (`competitions/2027.md`), and two more come
from its reference list (SDC-Scissor and the machine-learning test selection
paper). The rest:
- SensoDat, Frenetic and AmbieGen, for the data;
- the 2025 and 2026 reports of this track;
- the TCN paper, for the networks;
- the BeamNG.tech, gRPC and competition pages.

Three details differ from the sources:
- **Yoo and Harman:** Crossref lists two DOIs for the same article (`10.1002/stv.430` and `10.1002/stvr.430`). Both resolve, and we use the first.
- **Gambi et al., SBST 2022:** the call gives the year 2023, and Crossref gives 2022, which we use.
- **The 2026 report:** Crossref lists the fourth author as "Luigi Libero Lucio" without a family name. We wrote Luigi Libero Lucio Starace, the organizer named in the 2027 call. Check this on IEEE Xplore.

## Open decisions

- **Authors:** confirm the department, the city (the draft says Fortaleza) and
  the author order.
- **Page limit:** confirm it when the call for tool papers appears (see
  *Configuration*).
- **AI disclosure:** the forum points to ICST 2027's research-track guidelines.
  A sentence to adapt, once the authors have checked it is true: "The authors
  used Claude (Anthropic), an AI assistant, to help write the tool's code, run
  its experiments and draft this paper; they reviewed all of it and take full
  responsibility for its content."
- **Acknowledgment:** funding, if any.
- **The scoring:** once the organizers publish it, report CurveCut's score
  with it (now the paper reports right decisions and distance, as the
  repository does).
- **Before submitting:** delete every `\todo{...}` (they print in bold).
