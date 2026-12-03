# Quantara presentation: internal references and credits

Internal document for the team and the instructor if asked. These references were removed from the slides on purpose; keep them here.

## Course material

Page numbers are PDF page indices of the files in `references/`. Printed slide numbers can differ by one.

| Short name | File |
|---|---|
| INTRO | `Week 1-ICS 487-Course Introduction (1).pdf` |
| AG | `Week 4-6 ICS 487-Intelligent Agents.pdf` |
| KR | `Weeks 8-11-ICS 487-Knowledge Representation Methods.pdf` |
| CSP | `Weeks 12-13-ICS 487-Constraint Satisfaction Problem.pdf` |
| Rubric | `ICS 487-261-Course Projects and Topics Presentation Instructions (1).pdf`, p3 |

## Course concepts by slide

| Slide | Concept | Source |
|---|---|---|
| 1 · Quantara | IDSS development team roles (manager, programmer, domain expert, knowledge engineer) | KR p12–16 |
| 2 · Problem | Decision problems an IDSS supports | INTRO p21–22 |
| 3 · What we developed | An IDSS supports, not replaces, the decision maker | INTRO p21, p24 |
| 4 · How investors use it | Explanation facility | KR p21 |
| 5 · Hybrid Agentic IDSS | Data-, model- and knowledge-driven DSS | KR p3–10 |
| 5 | Agentic layer | AG p8 |
| 6 · Data and knowledge | Data acquisition | KR p6–8 |
| 6 | Knowledge acquisition: domain expert to knowledge engineer to knowledge base | KR p12–16 |
| 7 · Agents | Agent decision loop | AG p7 |
| 7 | PEAS | AG p27–40 |
| 7 | Agent types: knowledge-based, utility-based | AG p54–84 |
| 8 · Knowledge representation | Production systems, inference engine, explanations | KR p19–21 |
| 8 | Forward chaining | KR p93–104 |
| 8 | Semantic networks | KR p106–136 |
| 9 · Risk | Portfolio risk concepts | External: Markowitz (1952) |
| 10 · Optimization and CSP | CSP model: variables, domains, constraints | CSP p4–7 |
| 10 | Backtracking, MRV, LCV, forward checking | CSP p46–57 |
| 10 | Efficient frontier, Capital Market Line | External: Markowitz (1952), Tobin (1958), Sharpe (1964) |
| 11 · AI advisor | LLMs inside an IDSS | INTRO p25 |
| 11 | Explanation facility | KR p21 |
| 12 · Ethics and governance | Human-in-the-loop | AG p10 |
| 12 | Agent risks | AG p98 |
| 12 | Ethics | INTRO p23–24 |
| 13 · Evaluation | CSP heuristics and search effort | CSP p50–57 |
| 13 | Equal-weight baseline idea | External: DeMiguel et al. (2009) |

`docs/COURSE_TRACEABILITY.md` is the full mapping from features to course concepts.

## External sources
- Markowitz, H. (1952). Portfolio Selection. *The Journal of Finance*, 7(1), 77–91.
- Tobin, J. (1958). Liquidity Preference as Behavior Towards Risk. *Review of Economic Studies*, 25(2), 65–86.
- Sharpe, W. F. (1964). Capital Asset Prices: A Theory of Market Equilibrium under Conditions of Risk. *The Journal of Finance*, 19(3), 425–442.
- DeMiguel, V., Garlappi, L., and Uppal, R. (2009). Optimal Versus Naive Diversification. *Review of Financial Studies*, 22(5), 1915–1953.
- Data providers: Alpaca, Tiingo, FRED (Federal Reserve Bank of St. Louis).

## Image credits

All three engravings come from The Metropolitan Museum of Art Open Access collection (public domain, CC0). They were cropped, resized and recoloured in blue. Full metadata is in `assets/img/CREDITS.json`.

| File | Slide | Work |
|---|---|---|
| `storm.webp` | 2 | Wenceslaus Hollar, *A yacht and three warships in a storm*, 1665 (Met 361766) |
| `map.webp` | 6 | Sebastiano di Re, *Map of Greece*, from *Speculum Romanae Magnificentiae*, mid-16th century (Met 403169) |
| `forum.webp` | 14 | Giovanni Battista Piranesi, *The Forum Romanum, or Campo Vaccino*, ca. 1775 (Met 363420) |

**Typefaces.** Instrument Serif, Instrument Sans and IBM Plex Mono, under the SIL Open Font License. Licence files are in `assets/fonts/`.

**Interfaces.** The product screens on slides 1, 4 and 11 are HTML/CSS designs built for the deck, not screenshots. Each is labelled "Illustrative".
