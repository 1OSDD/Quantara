# Quantara: rehearsal guide

**Deck.** Open `Quantara_Final.html` in Chrome or Edge and press **F** for fullscreen.
- **→** or **Space** moves forward; **←** moves back.
- `Quantara_Final.pdf` is the backup (14 pages).

**Target.** About 12 minutes of speaking, plus a demo of about 2.5 minutes after slide 11. That is 14.5 minutes in total.

**Example portfolio.** Every slide uses the same illustrative portfolio for Tarek:
- **Today:** NVDA 25%, MSFT 20%, AAPL 20%, XLK 15%, SPY 20%. That is 80% *directly* in technology stocks and a technology fund. The S&P 500 fund adds some indirect technology exposure on top, so never call 80% the full look-through figure.
- **Alternative:** technology 30%, broad market 40%, bonds 20%, gold 10%.

**Before every run-through, read `Final_Verification_Checklist.md`.** Lines marked ⚠ below depend on features that were not finished on 30 Nov 2026. Use the alternative wording until the checklist item is ticked.

## Who speaks when

| Slides | Speaker | Time |
|---|---|---|
| 1–4 · Quantara, problem, what we developed, how investors use it | Ziyad | 3:00 |
| 5 · Hybrid Agentic IDSS | Osama | 0:50 |
| 6 · Data and knowledge acquisition | Omar | 0:50 |
| 7–8 · Agents, knowledge representation | Jamal | 2:00 |
| 9 · Risk; 10 (first half) · Optimization | Omar | 1:20 |
| 10 (second half) · CSP; 11 · AI advisor; demo | Osama drives; Omar narrates demo steps 2–4 | 4:10 |
| 12 · Ethics, governance and responsible AI | Ziyad | 0:50 |
| 13 · Evaluation | Jamal | 0:45 |
| 14 · Conclusion | Ziyad | 0:35 |

Approximate speaking time per person: Ziyad 4:25, Osama 3:30, Omar 2:55, Jamal 2:45.

**Rule for numbers.** In the demo, read numbers from the screen. Never say them from memory.

## Scripts

### 1 · Quantara (Ziyad)
Good morning. We are Team 1, and this is Quantara, an intelligent investment decision support system. It helps ordinary investors build portfolios, understand financial risks, and make better-informed decisions. I'm Ziyad, the project manager. Osama is our programmer, Omar is our domain expert, and Jamal is our knowledge engineer.

### 2 · The problem (Ziyad)
Meet Tarek, a new investor. Tarek owns five investments and feels diversified. But NVIDIA, Microsoft, Apple and a technology fund all depend on the same industry. Eighty percent of the money sits directly in technology, and the S&P 500 fund adds a little more. Different stocks, same risk. This happens for three reasons: too many investment choices, risk that is hard to understand, and poor diversification.

### 3 · What we developed (Ziyad)
We developed Quantara for investors like Tarek. It combines financial analysis, intelligent reasoning and conversational AI. With it, an investor can explore investments, build a portfolio, understand and improve its risk, and ask an AI investment advisor.

### 4 · How investors use Quantara (Ziyad)
This is how Tarek uses it. First, build and review a portfolio. Second, understand its risks: one industry dominates, eighty percent against a limit of thirty-five percent for the Growth profile. Third, review a suitable alternative, with before and after values. Nothing changes until Tarek approves. *Handover:* Osama will show what sits behind this screen.

### 5 · Hybrid Agentic IDSS (Osama)
Quantara is a hybrid agentic IDSS. It combines four approaches from the course.
- **Data-driven:** market data, historical prices and interest rates.
- **Model-driven:** mathematical models for risk, return and optimized allocations.
- **Knowledge-driven:** a knowledge base of rules and an inference engine that identify and explain risks.
- **Agentic:** agents coordinate the work across all three.

The investor makes the final decision, and governance surrounds every step. *Handover:* Omar.

### 6 · Data and knowledge acquisition (Omar)
Market data tells us what is happening. Investment knowledge tells us what it means.
- Alpaca provides market and cryptocurrency data. Tiingo provides historical financial data. FRED provides interest rates and economic data.
- We cover US stocks and ETFs, gold, bonds, Bitcoin and Ethereum.

For knowledge, I provide the finance knowledge as the domain expert. Jamal, our knowledge engineer, turns it into rules, investor preferences and constraints in the knowledge base. *Handover:* Jamal.

⚠ Name only the providers that are live on the day (checklist, slide 6).

### 7 · Intelligent agents (Jamal)
Five agents share the work, each with one job. The Market Data Agent collects and checks financial data. The Investor Profiling Agent learns the investor's goals and risk profile. The Risk Agent is a knowledge-based agent that identifies portfolio problems. The Optimization Agent is a utility-based agent that finds suitable alternatives. The AI Advisor is an LLM tool-use agent that answers the investor's questions. They follow one loop, with human oversight at the centre. Below is the PEAS description of the Risk Agent.

⚠ If the agents are not running as agents in the app on the day, say "We designed five agents". Do not walk through the Monitor and Learn stages of the loop as working features.

### 8 · Knowledge representation and inference (Jamal)
Here is how the Risk Agent reasons about Tarek's portfolio.
1. The fact base says technology is eighty percent.
2. The knowledge base holds a limit of thirty-five percent for the Growth profile, and a production rule: if technology exceeds the limit, identify concentration risk.
3. The inference engine uses forward chaining: eighty is more than thirty-five, so the rule fires.
4. Tarek reads the explanation: the portfolio is heavily concentrated in technology.

Below, a semantic network links assets, sectors and asset classes: NVIDIA and the technology fund both point to Technology, which is part of Equities. *Handover:* Omar.

### 9 · Portfolio risk analysis (Omar)
Quantara looks at three things. Concentration: how much sits in one asset or industry. Correlation: which investments move together. Volatility: how much the value goes up and down. Each square here is one percent. Tarek has eighty percent in technology and one asset class. The alternative has thirty percent and three asset classes. The financial engine calculates risk. The knowledge system interprets it.

### 10 · Portfolio optimization and CSP (Omar, then Osama)
**Omar:** Optimization finds a suitable balance between expected return and risk. The blue curve is the efficient frontier. Tarek's portfolio sits inside it, so it takes extra risk without extra expected return. *Handover:* Osama.

**Osama:** The constraint satisfaction problem makes sure the investor's requirements are met. Four variables, domains in steps of ten percent, and three constraints: a total of one hundred percent, technology at most thirty-five, gold exactly ten.
- MRV picks gold first, because only one value is left.
- LCV gives technology thirty percent, because that keeps the most options open.
- Forward checking leaves sixty percent for broad market and bonds.
- Backtracking tries another value whenever a choice fails.

The CSP keeps the portfolio within the rules; optimization finds the best balance inside them.

### 11 · AI investment advisor (Osama)
Tarek can also just ask. "Why is my portfolio risky?" The advisor explains the technology concentration and shows its evidence. "How can I improve it?" It suggests diversifying and shows an allocation to review. Behind this, an OpenRouter language model understands the question and calls Quantara's tools for financial analysis and knowledge-based reasoning. Every number comes from our engine. The financial engine calculates; the AI explains. Let us show you.

⚠ On 30 Nov 2026 the advisor was not built yet (OpenRouter key pending). If it is still not working, say "This is the designed conversation", and skip demo step 5.

### Live demo (about 2.5 minutes; Osama drives, Omar narrates steps 2–4)

**Check 30 minutes before:**
- The app runs locally.
- Tarek's demo portfolio, "Core Growth", is loaded with the slide weights.
- The data is fresh, or replay mode is ready.
- Browser zoom makes the screen readable.
- No `.env` file or terminal with keys is visible.

| Step | Action | Say |
|---|---|---|
| 1 | Home | "This is Tarek's home screen. The badge shows how fresh the prices are." |
| 2 | Open Core Growth, then the risk check | Read the concentration finding and the limit from the screen. |
| 3 | Open the explanation for the finding | "The explanation comes from the rule that fired." |
| 4 | "Improve this portfolio", then compare | Read the before and after weights from the screen. |
| 5 | Advisor: "Why is my portfolio risky?" | Point to the evidence under the answer. |
| 6 | "Use this mix", then approve the proposal | "Only now does anything change, and the decision is recorded." |

**If something fails:**
- No internet: switch to replay data and say so; the replay watermark is visible.
- Advisor fails: "Quantara works without the AI." Show the plain explanation from the risk check.
- App fails: go back to slides 4 and 11 and say they show the designed interface.

### 12 · Ethics, governance and responsible AI (Ziyad)
This is our team's course topic, and we applied it in six ways. Explainability: every recommendation comes with its reasons. Privacy: we limit the personal information shared with the AI. Fairness: the same criteria for every investor. Security: controlled access. Human-in-the-loop: the investor approves every change. Accountability: recommendations and decisions are recorded. Every recommendation goes through four steps: recommendation, validation, explanation, and investor approval. *Handover:* Jamal.

### 13 · How we evaluated Quantara (Jamal)
We evaluated three areas.
- **Financial correctness:** the formulas match known answers, and the optimizer matches the exact minimum-risk and maximum-Sharpe solutions.
- **Intelligent decision-making:** forward and backward chaining reach the expected conclusions, and the CSP solver reproduces the lecture examples. The heuristics reduce the search on 8-queens.
- **Reliability and responsible AI:** no change happens without approval, each investor sees only their own portfolios, and tampering with decision records is detected.

All of this runs as automated tests, and we report results as measured.

### 14 · Conclusion (Ziyad)
To conclude, we built a hybrid intelligent decision support system. It analyses financial risk and optimizes portfolios, explains its recommendations, and keeps a human in control. Better decisions begin with understanding. Thank you. We are happy to take your questions.

## Likely questions

**1. Is this real market data?** (Omar)
Yes, for the providers that are live. Every number shows its source and time. If data is missing, the screen says so; replay data is watermarked.

**2. What if the AI makes a mistake?** (Osama)
The AI never calculates numbers and cannot change the portfolio. Numbers come from our engine through tools. With the AI turned off, Quantara still gives plain explanations.

**3. Why is this an IDSS and not a dashboard?** (Ziyad)
A dashboard shows data. Quantara also reasons: rules interpret the data, the optimizer and the CSP propose alternatives, and every suggestion is explained before the investor decides.

**4. Why forward chaining for risk?** (Jamal)
We start from the portfolio facts and want every conclusion that follows from them, so we work forward from the data. (If asked: the profile questionnaire uses backward chaining in the code, but we left it off the slides.)

**5. Why a CSP if you already optimize?** (Osama)
The CSP finds which allocations satisfy every requirement, and it tells us when none exists. Optimization then chooses the best balance among them.

**6. Where does the 35% limit come from?** (Omar)
It is a Quantara policy assumption for the Growth profile, not a law or an industry standard. It lives in a versioned policy file.

**7. Is 80% the real technology exposure?** (Omar)
It is the direct exposure: the three tech stocks and the tech fund. The S&P 500 fund adds more indirectly, so the true figure is higher.

**8. Does Quantara guarantee better returns?** (Omar)
No. Expected returns are estimates, and simple equal weighting is often hard to beat out of sample.

**9. Does any agent learn?** (Jamal)
Not in the current system. The loop diagram shows the general agent cycle from the course; none of our five agents is presented as a learning agent.
