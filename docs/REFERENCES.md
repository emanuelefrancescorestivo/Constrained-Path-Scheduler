# References

The single bibliography of this repository. Documents and code cite an entry as
`[ref:key]`; `tests/test_references.py` fails if a key does not resolve, if an
entry is never cited, if two entries share a title under different authors, if an
author list is a placeholder, or if a "Surname et al. (year)" in the text does not
match an entry's first author and year. The January 2026 bibliography failed two
of those checks (AUDIT.md item 9).

Every entry says how it was checked. **checked** means the details below were
read, on the date given, from the source named in "checked against", never filled
in from memory. **unchecked** means they come from a search engine's index of the
publisher's page, because the publisher's page could not be reached from the
environment the rest of the project was built in; those entries must be checked
against the publisher's page before anything is published, and they say so.

### ye2022
- authors: Junyao Ye; Jingyong Su; Yilong Cao
- title: A Stochastic Shortest Path Algorithm for Optimizing Spaced Repetition Scheduling
- year: 2022
- venue: ACM SIGKDD Conference on Knowledge Discovery and Data Mining (KDD 2022), pages 4381–4390
- doi: 10.1145/3534678.3539081
- status: checked
- checked against: the BibTeX record in the authors' repository, github.com/maimemo/SSP-MMC, README (authors, title, year, publisher ACM, DOI, pages), 2026-09-28. The conference name comes from the DOI record's search index; dl.acm.org itself was not reachable.

### reddy2016
- authors: Siddharth Reddy; Igor Labutov; Siddhartha Banerjee; Thorsten Joachims
- title: Unbounded Human Learning: Optimal Scheduling for Spaced Repetition
- year: 2016
- venue: ACM SIGKDD International Conference on Knowledge Discovery and Data Mining (KDD 2016), pages 1815–1824
- doi: 10.1145/2939672.2939850
- status: unchecked
- checked against: a search engine's index of dl.acm.org, dblp and arXiv (1602.07032), 2026-09-28. All three sites were blocked from the build environment.

### balkanski2023
- authors: Eric Balkanski; Noemie Perivier; Clifford Stein; Hao-Ting Wei
- title: Energy-Efficient Scheduling with Predictions
- year: 2023
- venue: Advances in Neural Information Processing Systems 36 (NeurIPS 2023)
- status: unchecked
- checked against: a search engine's index of proceedings.neurips.cc, 2026-09-28; the site was blocked from the build environment. The January 2026 proposal listed this paper with its authors as "[Authors]".

### fsrs-wiki
- authors: open-spaced-repetition contributors
- title: The Algorithm (awesome-fsrs wiki)
- year: 2026
- venue: github.com/open-spaced-repetition/awesome-fsrs/wiki/The-Algorithm
- status: checked
- checked against: the page source, raw.githubusercontent.com/wiki/open-spaced-repetition/awesome-fsrs/The-Algorithm.md, 2026-09-28: the FSRS-4.5 default parameters, the FSRS v4 formulas FSRS-4.5 keeps, the FSRS-4.5 forgetting curve, and the absence of a post-lapse clamp (AUDIT.md item 27). A wiki changes; the year is the year it was read.

### py-fsrs-2.5.1
- authors: Jarrett Ye
- title: fsrs 2.5.1 (py-fsrs), Free Spaced Repetition Scheduler
- year: 2024
- venue: Python Package Index, pypi.org/project/fsrs/2.5.1; source github.com/open-spaced-repetition/py-fsrs
- status: checked
- checked against: the PyPI metadata (name, version, author) and the installed source, which `benchmarks/fsrs_reference.py` runs, 2026-09-28. The release year is taken from PyPI's upload date in its JSON record.

### anki-manual
- authors: Ankitects and contributors
- title: The Anki Manual, Deck Options, FSRS
- year: 2026
- venue: docs.ankiweb.net/deck-options.html; source github.com/ankitects/anki-manual, src/deck-options.md
- status: checked
- checked against: the manual's source on GitHub, 2026-09-28: "The default is 90%, which offers a good balance of retention and workload. Above 90% the workload increases very quickly". docs.ankiweb.net itself was not reachable.

### nilsson1980
- authors: Nils J. Nilsson
- title: Principles of Artificial Intelligence
- year: 1980
- venue: Tioga Publishing Company, Palo Alto
- status: unchecked
- checked against: a search engine's index of the book's review in Artificial Intelligence (ScienceDirect) and of Stanford's digital repository, 2026-09-28; both were blocked from the build environment. Cited for the AO* algorithm.

### hansen2001
- authors: Eric A. Hansen; Shlomo Zilberstein
- title: LAO*: A heuristic search algorithm that finds solutions with loops
- year: 2001
- venue: Artificial Intelligence 129(1–2), pages 35–62
- status: unchecked
- checked against: a search engine's index of sciencedirect.com and of the authors' copy at rbr.cs.umass.edu, 2026-09-28; both were blocked from the build environment.

### dunlosky2013
- authors: John Dunlosky; Katherine A. Rawson; Elizabeth J. Marsh; Mitchell J. Nathan; Daniel T. Willingham
- title: Improving Students' Learning With Effective Learning Techniques: Promising Directions From Cognitive and Educational Psychology
- year: 2013
- venue: Psychological Science in the Public Interest 14(1), pages 4–58
- doi: 10.1177/1529100612453266
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 26173288 (authors, title, journal, volume, pages, DOI), 2026-10-15: ten techniques reviewed; practice testing and distributed practice rated high utility; elaborative interrogation, self-explanation and interleaved practice moderate; summarization, highlighting, the keyword mnemonic, imagery for text and rereading low ("practice testing instead of rereading"). On 2026-09-29 only a search engine's index could be read; the monograph itself was not read.

The entries below are the evidence behind the product's engagement design
(docs/MARKET.md §3, DECISIONS.md D9 and D12). All were found by web search on
2026-10-08 from an environment that could search but not open pages, so all were
**unchecked**; those a tip cites (DECISIONS.md D62) were read at a research
database on 2026-10-15 and are marked checked. Where a source gave surnames only,
the entry gives surnames only.

### lally2010
- authors: Phillippa Lally; Cornelia H. M. van Jaarsveld; Henry W. W. Potts; Jane Wardle
- title: How are habits formed: Modelling habit formation in the real world
- year: 2010
- venue: European Journal of Social Psychology 40(6), pages 998–1009
- doi: 10.1002/ejsp.674
- status: checked
- checked against: the publisher's abstract as deposited with Crossref (the DOI's record), 2026-10-15: 96 volunteers chose an eating, drinking or activity behaviour to carry out daily for 12 weeks; 82 gave enough data; the time to reach 95 % of their asymptote of automaticity ranged from 18 to 254 days; missing one opportunity did not materially affect habit formation. Crossref dates the online publication 16 July 2009; the volume is 2010's. The median of 66 days comes from secondary summaries (2026-10-08), not from the abstract.

### silverman2023
- authors: Jackie Silverman; Alixandra Barasch
- title: On or Off Track: How (Broken) Streaks Affect Consumer Decisions
- year: 2023
- venue: Journal of Consumer Research
- doi: 10.1093/jcr/ucac029
- status: unchecked
- checked against: a search engine's index of the University of Delaware repository (udspace.udel.edu), the University of Colorado's faculty pages and news release, 2026-10-08: seven studies; intact streaks shown in logs increase later engagement relative to broken ones; the effect is larger when people blame themselves and smaller when the streak can be repaired. The full text was not read.

### gollwitzer2006
- authors: Peter M. Gollwitzer; Paschal Sheeran
- title: Implementation intentions and goal achievement: A meta-analysis of effects and processes
- year: 2006
- venue: Advances in Experimental Social Psychology 38, pages 69–119
- doi: 10.1016/S0065-2601(06)38002-1
- status: checked
- checked against: the abstract in Semantic Scholar's record of the DOI and Crossref's record (authors, title, volume, pages), 2026-10-15: 94 independent tests; implementation intentions ("If situation Y is encountered, then I will initiate goal-directed behavior X!") had a positive effect of medium-to-large magnitude (d = .65) on goal attainment; they helped to initiate goal striving, shield it from unwanted influences, and disengage from failing courses of action. The chapter itself was not read.

### hamari2014
- authors: Hamari; Koivisto; Sarsa
- title: Does Gamification Work? A Literature Review of Empirical Studies on Gamification
- year: 2014
- venue: Proceedings of the 47th Hawaii International Conference on System Sciences (HICSS)
- status: unchecked
- checked against: a search engine's index of Aalto University's research portal and the authors' research group's page (gamification-research.org), 2026-10-08: mostly positive effects, dependent on context and users; novelty effects among the recurring caveats. The paper's count of 24 studies comes from a secondary summary.

### koivisto2019
- authors: Koivisto; Hamari
- title: The rise of motivational information systems: A review of gamification research
- year: 2019
- venue: journal article, as recorded by the University of Turku repository (utupub.fi); the journal was not confirmed from the publisher
- status: unchecked
- checked against: a search engine's index of utupub.fi and research.utu.fi, 2026-10-08: 819 studies reviewed; results lean positive with a remarkable amount of mixed results.

### castro2025
- authors: Castro; Valença
- title: Teaching or Manipulating? On the Adoption of Bright and Deceptive Patterns by Duolingo
- year: 2025
- venue: Brazilian Symposium on Human Factors in Computing Systems (IHC), SBC Open Library (sol.sbc.org.br)
- status: unchecked
- checked against: a search engine's index of sol.sbc.org.br and deceptive.design, 2026-10-08: a qualitative review of Duolingo's interface finding manipulative patterns (excessive notifications, emotionally charged visuals) next to ethical ones. The year is the search summary's.

### hepi2025
- authors: Josh Freeman
- title: Student Generative AI Survey 2025
- year: 2025
- venue: Higher Education Policy Institute (HEPI) and Kortext, hepi.ac.uk
- status: unchecked
- checked against: a search engine's index of hepi.ac.uk, 2026-10-08: 1,041 UK undergraduates surveyed by Savanta; 92 % use AI in some form, 88 % for assessments; deterred by fear of being accused of cheating (53 %) and false results (51 %).

The entries below are the evidence behind the analytics (docs/ANALYTICS.md,
DECISIONS.md D22 to D24). All were found by web search on 2026-10-08 and read as
abstracts or secondary summaries, from an environment that could search but not
open pages, so all were **unchecked**; those a tip cites (DECISIONS.md D62) were
read at a research database on 2026-10-15 and are marked checked. Where the
sources gave an incomplete author list, the entry says so instead of completing it
from memory.

### harkin2016
- authors: B. Harkin; T. L. Webb; B. P. Chang; A. Prestwich; M. Conner; I. Kellar; Y. Benn; P. Sheeran
- title: Does monitoring goal progress promote goal attainment? A meta-analysis of the experimental evidence
- year: 2016
- venue: Psychological Bulletin 142(2), pages 198–229
- doi: 10.1037/bul0000025
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 26479070, 2026-10-15: 138 studies (N = 19,951) randomly allocating an intervention to promote progress monitoring against a control; monitoring rose (d+ = 1.98) and goal attainment rose (d+ = 0.40, 95 % CI 0.32 to 0.48); larger effects when outcomes were reported or made public and when the information was physically recorded. That most studies were about health behaviours comes from secondary summaries (2026-10-08), not from the abstract.

### kivetz2006
- authors: Kivetz; Urminsky; Zheng
- title: The Goal-Gradient Hypothesis Resurrected: Purchase Acceleration, Illusionary Goal Progress, and Customer Retention
- year: 2006
- venue: Journal of Marketing Research 43(1), pages 39–58
- doi: 10.1509/jmkr.43.1.39
- status: unchecked
- checked against: a search engine's index of Columbia Business School's research pages and the authors' working paper (business.columbia.edu), 2026-10-08: café customers bought more often as a free coffee came closer; a 12-stamp card with 2 bonus stamps was completed faster than a 10-stamp card; raters visited more and quit less near the reward. The published article was not read.

### etkin2016
- authors: Jordan Etkin
- title: The Hidden Cost of Personal Quantification
- year: 2016
- venue: Journal of Consumer Research 42(6), pages 967–984
- status: unchecked
- checked against: a search engine's index of Duke Fuqua's summary and the manuscript on marketing.wharton.upenn.edu, 2026-10-08: six experiments (walking, reading, colouring); measurement increased output and decreased enjoyment, continued engagement and subjective well-being. The published article was not read.

### butler2011
- authors: A. C. Butler; L. K. Fazio; E. J. Marsh
- title: The hypercorrection effect persists over a week, but high-confidence errors return
- year: 2011
- venue: Psychonomic Bulletin & Review 18(6), pages 1238–1244
- doi: 10.3758/s13423-011-0173-y
- status: checked
- checked against: the abstract in PubMed's record 21989771 (authors, journal, volume, issue, pages, DOI), 2027-01-02: general-knowledge questions about science, each answer rated for confidence and then corrected; half the participants answered again at once, half after a week; errors made with higher confidence were more often corrected, both at once and after a week, but fewer errors were corrected after the week, and high-confidence errors were then more likely than low-confidence ones to be made again. The full text was not read.

### deci1999
- authors: E. L. Deci; R. Koestner; R. M. Ryan
- title: A meta-analytic review of experiments examining the effects of extrinsic rewards on intrinsic motivation
- year: 1999
- venue: Psychological Bulletin 125(6), pages 627–668
- doi: 10.1037/0033-2909.125.6.627
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 10589297 (authors, journal, volume, issue, pages, DOI), 2026-10-22: a meta-analysis of 128 studies; engagement-, completion- and performance-contingent rewards undermined free-choice intrinsic motivation (d = -0.40, -0.36, -0.28), as did all tangible and all expected rewards; positive feedback enhanced free-choice behaviour (d = 0.33) and self-reported interest (d = 0.31); tangible rewards tended to be more detrimental for children than college students; the authors review 4 previous meta-analyses and detail how their methods, analyses and results differed. The full text was not read.

### foster2001
- authors: Foster; seven further authors, not listed by the sources read
- title: A New Approach to Monitoring Exercise Training
- year: 2001
- venue: Journal of Strength and Conditioning Research 15(1), pages 109–115
- status: unchecked
- checked against: a search engine's index of the abstract (scinapse.io, sponet.de) and a later review of the method (PMC5673663), 2026-10-08: session RPE (a 0 to 10 rating times the session's minutes) tracked a heart-rate method in cycling and basketball. The paper was not read.

### strava-ff
- authors: Strava, Inc.
- title: Fitness & Freshness
- year: 2026
- venue: Strava Support, support.strava.com (a help article; the year is the year it was consulted)
- status: unchecked
- checked against: a search engine's index of support.strava.com and road.cc, 2026-10-08: a subscriber chart of fitness, fatigue and form from Training Load or Relative Effort (heart rate or perceived exertion), an impulse-response model; "the overall numbers aren't as important as general trends". The help article itself was not opened.

### dai2014
- authors: Hengchen Dai; Katherine L. Milkman; Jason Riis
- title: The Fresh Start Effect: Temporal Landmarks Motivate Aspirational Behavior
- year: 2014
- venue: Management Science 60(10), pages 2563–2582
- doi: 10.1287/mnsc.2014.1901
- status: checked
- checked against: Crossref's record of the DOI (authors, journal, volume, issue, pages) with the publisher's abstract, 2027-01-02: three archival field studies; searches for the word "diet", visits to a gym and commitments to goals all rise after temporal landmarks (the outset of a week, a month, a year or a semester; a birthday; a holiday). The full text was not read.

### beshears2021
- authors: John Beshears; Hae Nim Lee; Katherine L. Milkman; Robert Mislavsky; Jessica Wisdom
- title: Creating Exercise Habits Using Incentives: The Trade-off Between Flexibility and Routinization
- year: 2021
- venue: Management Science 67(7), pages 4139–4171
- doi: 10.1287/mnsc.2020.3706
- status: checked
- checked against: Crossref's record of the DOI (authors, journal, volume, issue, pages) with the publisher's abstract, 2027-01-02: a field experiment; people paid for each visit to the gym within a planned daily window of two hours went less than people paid for each day they went at any time, both during the intervention and after the payments ended. The full text was not read.

### milkman2021
- authors: Katherine L. Milkman; Dena Gromet; Hung Ho; forty further authors
- title: Megastudies improve the impact of applied behavioural science
- year: 2021
- venue: Nature 600(7889), pages 478–483
- doi: 10.1038/s41586-021-04128-4
- status: checked
- checked against: Crossref's record of the DOI (authors, journal, volume, issue, pages) and the abstract in Europe PMC's record of PubMed 34880497, 2027-01-02: 61,293 members of an American fitness chain, 54 digital programmes of four weeks; 45% of them raised weekly visits, by 9% to 27%; the best offered microrewards for returning to the gym after a missed workout; 8% changed behaviour measurably after the four weeks; impartial judges failed to predict which would work. The full text was not read.

### imundo2025
- authors: Megan N. Imundo; Courtney M. Clark; Elizabeth Ligon Bjork; Melissa Paquette-Smith
- title: The Effects of Collaborative Practice Testing on Memory for Course Content in Introductory Psychology
- year: 2025
- venue: Teaching of Psychology 52(4), 403-410
- doi: 10.1177/00986283251316581
- status: checked
- checked against: Crossref's record of the DOI (authors, journal, volume, issue, pages, abstract), 2027-01-02: in a large course students took practice tests with others and alone; the ones with others did better on surprise tests taken alone about one and two weeks later (n = 569); exercises to get the group together first changed nothing. The full text was not read.

### smith2009
- authors: M. K. Smith; W. B. Wood; W. K. Adams; C. Wieman; J. K. Knight; N. Guild; T. T. Su
- title: Why Peer Discussion Improves Student Performance on In-Class Concept Questions
- year: 2009
- venue: Science 323(5910), 122-124
- doi: 10.1126/science.1165919
- status: checked
- checked against: Crossref's record of the DOI (authors, journal, volume, issue, pages, abstract), 2027-01-02: in an undergraduate course of genetics each question was answered alone, discussed, answered again, and followed by one on the same idea answered alone; discussion enhanced understanding even when none of a group knew the right answer at first. The full text was not read.

### kobayashi2024
- authors: K. Kobayashi
- title: Interactive Learning Effects of Preparing to Teach and Teaching: a Meta-Analytic Approach
- year: 2024
- venue: Educational Psychology Review 36(1), article 26
- doi: 10.1007/s10648-024-09871-4
- status: checked
- checked against: Crossref's record of the DOI (author, journal, volume, issue, article number) and the abstract in Consensus's record of the paper, 2027-01-02: a meta-analysis of 39 studies; teaching after studying, against studying alone, g = 0.27 (95% CI 0.15 to 0.39); with the expectation of teaching before studying g = 0.48 (0.34 to 0.63), without it g = -0.02 (-0.14 to 0.11), whatever the strategy it was compared with and whether the teaching was written or not; in 14 studies, teaching after studying with that expectation against studying with it alone, g = 0.38 (0.17 to 0.60). The full text was not read.

### koriat2005
- authors: Asher Koriat; Robert A. Bjork
- title: Illusions of competence in monitoring one's knowledge during study
- year: 2005
- venue: Journal of Experimental Psychology: Learning, Memory, and Cognition 31(2), pages 187–194
- doi: 10.1037/0278-7393.31.2.187
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 15755238, 2026-10-15: judgments of learning are made in the presence of information that is absent but solicited at test; failing to discount it can instil a sense of competence during learning that proves unwarranted during testing; studied with a paired-associates task.

### adesope2017
- authors: Olusola O. Adesope; Dominic A. Trevisan; Narayankripa Sundararajan
- title: Rethinking the Use of Tests: A Meta-Analysis of Practice Testing
- year: 2017
- venue: Review of Educational Research 87(3), pages 659–701
- doi: 10.3102/0034654316689306
- status: checked
- checked against: the publisher's abstract as deposited with Crossref (api.crossref.org, the DOI's record), 2026-10-15: practice tests were more beneficial for learning than restudying and all other comparison conditions; mean effects were moderated by the tests' features, the participants and studies, the outcomes and the methods. The article was not read, so its count of studies is not given (summaries say 118 or 188 articles, 272 effect sizes).

### cepeda2006
- authors: N. J. Cepeda; H. Pashler; E. Vul; J. T. Wixted; D. Rohrer
- title: Distributed practice in verbal recall tasks: A review and quantitative synthesis
- year: 2006
- venue: Psychological Bulletin 132(3), pages 354–380
- doi: 10.1037/0033-2909.132.3.354
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 16719566, 2026-10-15: 839 assessments of distributed practice in 317 experiments located in 184 articles; the inter-study interval producing maximal retention increased as the retention interval increased. The article was not read.

### roig2013
- authors: Marc Roig; Sasja Nordbrandt; Svend Sparre Geertsen; Jens Bo Nielsen
- title: The effects of cardiovascular exercise on human memory: A review with meta-analysis
- year: 2013
- venue: Neuroscience & Biobehavioral Reviews 37(8), pages 1645–1666
- doi: 10.1016/j.neubiorev.2013.06.012
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 23806438, 2026-10-15: 29 and 21 studies of acute and long-term interventions; acute exercise SMD 0.26 on short-term memory and 0.52 (moderate to large) on long-term memory; long-term training SMD 0.15 on short-term memory and 0.07 (not significant) on long-term memory. The article was not read.

### prokopidis2023
- authors: Prokopidis; further authors, not listed by the sources read
- title: Effects of creatine supplementation on memory in healthy individuals: a systematic review and meta-analysis of randomized controlled trials
- year: 2023
- venue: Nutrition Reviews 81(4) (online August 2022)
- status: unchecked
- checked against: a search engine's index of PMC9999677 and news summaries, 2026-10-08: 10 trials reviewed, 8 meta-analysed; SMD 0.29 (95 % CI 0.04 to 0.53, I² = 66 %); clearer in the two trials of older adults (66 to 76) than in younger people. The article was not read.

### the2021
- authors: Anna McKie
- title: StuDocu: academics angry as lecture notes shared without consent
- year: 2021
- venue: Times Higher Education, 29 September 2021
- status: unchecked
- checked against: a search engine's index of timeshighereducation.com, 2026-10-08: lecturers' handouts, slides and test questions found on the platform beside students' notes; 15 million users, 2,000 universities and over 4 million documents as the company reported; premium access bought or earned by uploading. The article itself was not opened.

The entries below are the evidence of the engine review (docs/ENGINE-REVIEW.md,
DECISIONS.md D44 onwards), looked up on 2026-10-13 from an environment that could
open most pages. **checked** says which page was read; **unchecked** says where a
detail came from when the publisher's page could not be opened.

### kukushkin2024
- authors: N. V. Kukushkin; R. E. Carney; T. Tabassum; T. J. Carew
- title: The massed-spaced learning effect in non-neural human cells
- year: 2024
- venue: Nature Communications 15
- doi: 10.1038/s41467-024-53922-x
- status: checked
- checked against: the IDEAS/RePEc record (title, authors, journal, volume, year, DOI, abstract), 2026-10-13: two immortalised non-neural cell lines with a CREB-dependent luciferase reporter; four spaced pulses gave stronger, more sustained expression and ERK and CREB activation than one massed pulse; blocking ERK or CREB removed the effect. nature.com redirected to a login and was not read.

### cepeda2008
- authors: N. J. Cepeda; E. Vul; D. Rohrer; J. T. Wixted; H. Pashler
- title: Spacing Effects in Learning: A Temporal Ridgeline of Optimal Retention
- year: 2008
- venue: Psychological Science 19(11), pages 1095–1102
- doi: 10.1111/j.1467-9280.2008.02209.x
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 19076480 (authors, journal, volume, pages, DOI), 2026-10-15, as on the University of South Florida's Scholar Commons record (digitalcommons.usf.edu/psy_facpub/1766), 2026-10-13: more than 1,350 people, a review after gaps of up to 3.5 months, a final test up to a year later; the optimal gap was about 20 to 40 % of a 1-week test delay and 5 to 10 % of a 1-year delay.

### karpicke2009
- authors: Jeffrey D. Karpicke; Andrew C. Butler; Henry L. Roediger III
- title: Metacognitive strategies in student learning: Do students practise retrieval when they study on their own?
- year: 2009
- venue: Memory 17(4), pages 471–479
- doi: 10.1080/09658210802647009
- status: checked
- checked against: the article's PDF hosted by Washington University in St. Louis (title page and abstract), 2026-10-13: 177 college students surveyed; a majority repeatedly reread notes or textbooks, relatively few practised retrieval; the authors propose illusions of competence.

### rasch2013
- authors: Björn Rasch; Jan Born
- title: About Sleep's Role in Memory
- year: 2013
- venue: Physiological Reviews 93(2), pages 681–766
- status: checked
- checked against: PMC3768102 (abstract and opening sections), 2026-10-13: sleep actively consolidates memory; reactivation during slow-wave sleep, coordinated by slow oscillations, spindles and ripples, moves memories to long-term cortical storage.

### mazza2016
- authors: Stéphanie Mazza; Emilie Gerbier; Marie-Paule Gustin; Zumrut Kasikci; Olivier Koenig; Thomas C. Toppino; Michel Magnin
- title: Relearn Faster and Retain Longer
- year: 2016
- venue: Psychological Science 27(10), pages 1321–1330
- doi: 10.1177/0956797616659930
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 27530500 and Crossref's record of the DOI (authors, title, journal, volume, pages), 2026-10-15: 40 participants practised foreign vocabulary to a perfect level in two sessions 12 hours apart, half with a night's sleep between them; sleeping between the sessions halved the practice needed and gave much better retention a week and six months later. The Association for Psychological Science's press release (2026-10-13) adds the subtitle "Along With Practice, Sleep Makes Perfect", which the records do not carry.

### vandongen2016
- authors: E. V. van Dongen; I. H. P. Kersten; I. C. Wagner; R. G. M. Morris; G. Fernández
- title: Physical Exercise Performed Four Hours after Learning Improves Memory Retention and Increases Hippocampal Pattern Similarity during Retrieval
- year: 2016
- venue: Current Biology 26(13), pages 1722–1727
- doi: 10.1016/j.cub.2016.04.071
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 27321998, 2026-10-15: three randomly assigned groups learned picture-location associations; exercise 4 hours later, but not immediately after, improved retention at a cued-recall test 48 hours later. The number of participants (72) and the exercise (35 minutes of interval training) come from Harvard Health Publishing's summary, 2026-10-13, not from the abstract.

### smarr2018
- authors: Benjamin L. Smarr; Aaron E. Schirmer
- title: 3.4 million real-world learning management system logins reveal the majority of students experience social jet lag correlated with decreased performance
- year: 2018
- venue: Scientific Reports
- status: checked
- checked against: PMC5876324, 2026-10-13: 14,894 students over four semesters at Northeastern Illinois University; about 60 % with social jet lag; misalignment correlated with lower grades; observational, one university.

### bettencourt2024
- authors: C. Bettencourt; L. Pires; F. Almeida; M. Vilar; H. Cruz; J. Leitão; A. A. Gomes
- title: Chronotype, Time of Day, and Children's Cognitive Performance in Remote Neuropsychological Assessment
- year: 2024
- venue: Behavioral Sciences 14(4), 310
- status: checked
- checked against: PMC11047315 (its review of the literature), 2026-10-13: synchrony and asynchrony effects are both reported, the evidence is mixed, most of it in adults; a meta-analysis of students found eveningness related to cognitive ability with r = 0.08.

### pan2023
- authors: Steven C. Pan; Shana K. Carpenter
- title: Prequestioning and pretesting effects: A review of empirical research, theoretical perspectives, and implications for educational practice
- year: 2023
- venue: Educational Psychology Review 35(4), article 97
- doi: 10.1007/s10648-023-09814-5
- status: checked
- checked against: the publisher's abstract as deposited with Crossref (the DOI's record), 2026-10-15: prequestioning or pretesting can benefit learning if there is an opportunity to study the correct answers afterwards; shown with texts, videos and lectures despite many wrong first answers; the enhancement may vary with the procedure and how learning is assessed; the mechanisms need further research. The publisher's page redirected to a login on 2026-10-13; the review itself was not read.

### yang2021
- authors: Chunliang Yang; Liang Luo; Miguel A. Vadillo; Rongjun Yu; David R. Shanks
- title: Testing (quizzing) boosts classroom learning: A systematic and meta-analytic review
- year: 2021
- venue: Psychological Bulletin 147(4), pages 399–435
- doi: 10.1037/bul0000309
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 33683913 (authors, journal, volume, pages, DOI), 2026-10-15: 48,478 students' data from 222 independent studies; testing raised achievement to a medium extent (g = 0.499), modulated by, among others, the learning strategy in the control condition, test format consistency, corrective feedback, the number of test repetitions and the design. The full text was not read.

### sana2023
- authors: Faria Sana
- title: Test first, learn later: The power of pretesting to enhance learning
- year: 2023
- venue: Psychonomic Society, Featured Content, 29 August 2023
- status: checked
- checked against: the post itself (featuredcontent.psychonomic.org), 2026-10-13: a narrative summary of pretesting studies; about 12 percentage points higher on a later exam; 13 points on end-of-week quizzes and 12 on midterms up to seven weeks later in Yan and Sana's study. No meta-analysis; the author's own studies are among those described.

### rohrer2020
- authors: D. Rohrer; R. F. Dedrick; M. K. Hartwig; C.-N. Cheung
- title: A Randomized Controlled Trial of Interleaved Mathematics Practice
- year: 2020
- venue: Journal of Educational Psychology 112(1), pages 40–52
- doi: 10.1037/edu0000367
- status: checked
- checked against: the What Works Clearinghouse's review (ies.ed.gov/ncee/wwc/Study/88770), 2026-10-13 and again 2026-10-15: 787 grade-7 students, cluster-randomised; interleaved 62.17 against 37.60 for the comparison group (labelled "business as usual") on a test the authors wrote, 43 days later; an improvement index of 31; meets standards without reservations. The DOI, journal, volume and pages from Crossref's record, 2026-10-15; Crossref carries no abstract.

### srs-benchmark
- authors: open-spaced-repetition contributors
- title: SRS Benchmark
- year: 2026
- venue: GitHub, github.com/open-spaced-repetition/srs-benchmark
- status: checked
- checked against: the repository's README, 2026-10-13: 9,999 collections and about 350 million reviews without same-day reviews; log loss, RMSE (bins) and AUC per model; FSRS-6 0.3460, FSRS-4.5 0.3625, FSRS-7 default 0.3620 and fitted 0.3401, LSTM 0.3332, RWKV-Instant 0.2773 (log loss).

### py-fsrs-2026
- authors: open-spaced-repetition contributors
- title: py-fsrs (README, October 2026)
- year: 2026
- venue: GitHub, github.com/open-spaced-repetition/py-fsrs
- status: checked
- checked against: the repository's README, 2026-10-13: MIT licence, 21 weights by default, an `optimizer` extra (`pip install "fsrs[optimizer]"`) that fits parameters to a review log; no recommended minimum number of reviews is given.

### py-fsrs-6.3.2
- authors: Jarrett Ye, Joshua Hamilton
- title: fsrs 6.3.2 (py-fsrs), Free Spaced Repetition Scheduler
- year: 2026
- venue: Python Package Index, pypi.org/project/fsrs/6.3.2; source github.com/open-spaced-repetition/py-fsrs
- status: checked
- checked against: the PyPI JSON record (name, version, authors, MIT licence, uploaded 2026-08-09) and the installed source, which `benchmarks/fsrs6_reference.py` runs, 2026-10-14: the 21 default weights, the FSRS-6 forgetting curve with its decay weight, the same-day update, the post-lapse cap.

### typesafe-jev
- authors: TypeSafe AI
- title: Jev documentation and home page
- year: 2026
- venue: docs.typesafe.ai and typesafe.ai
- status: checked
- checked against: docs.typesafe.ai/introduction and typesafe.ai, 2026-10-13: a "System One" model returning typed answers (choice, score, a yes/no probability) with confidence; "193.6x Faster, 444.6x Cheaper" on TypeSafe's own System One workflows; early access; no latency, data-handling or deployment terms stated on those pages.

### firecrawl-jev
- authors: Firecrawl
- title: What Is Jev? Inside TypeSafe's Decision-Only AI Model and Its Developer Use Cases
- year: 2026
- venue: firecrawl.dev blog
- status: checked
- checked against: the post, 2026-10-13: TypeSafe's list of limits for Jev 1.13 (weak at maths and counting, dates read as text, multi-hop questions less accurate); hosted access only; sign-ups paused on 22 September 2026; independent tests reported by Every and others.

### or-tools
- authors: Google
- title: OR-Tools, with the CP-SAT solver
- year: 2026
- venue: github.com/google/or-tools and developers.google.com/optimization
- status: checked
- checked against: the repository's README (Apache License 2.0; CP-SAT included) and the CP-SAT page (Python, C++, Java, C#), 2026-10-13; the PyPI JSON record of ortools 9.15.6755 (Apache 2.0, uploaded 2026-01-14), the version `benchmarks/cpsat_trial.py` ran with, 2026-10-14.

The entries below are the evidence behind the tips (DECISIONS.md D62), looked up on
2026-10-15. Each was read at the record named in "checked against": Europe PMC's
copy of a PubMed record, the publisher's abstract as deposited with Crossref, or the
publisher's own page. A tip may cite only a checked entry (`tests/test_tips.py`).

### okano2019
- authors: Kana Okano; Jakub R. Kaczmarzyk; Neha Dave; John D. E. Gabrieli; Jeffrey C. Grossman
- title: Sleep quality, duration, and consistency are associated with better academic performance in college students
- year: 2019
- venue: npj Science of Learning 4, article 16
- doi: 10.1038/s41539-019-0055-z
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 31583118 (PMC6773696) and Crossref's record, 2026-10-15: wearable trackers given to 100 students of an introductory college chemistry class, 88 completing; better quality, longer and more consistent sleep correlated with better grades; no relation for the single night before a test, while the week and the month before did correlate; sleep measures accounted for nearly 25 % of the variance in academic performance. nature.com redirected to a login.

### albulescu2022
- authors: Patricia Albulescu; Irina Macsinga; Andrei Rusu; Coralia Sulea; Alexandra Bodnaru; Bogdan Tudor Tulbure
- title: "Give me a break!" A systematic review and meta-analysis on the efficacy of micro-breaks for increasing well-being and performance
- year: 2022
- venue: PLOS ONE 17(8), e0272460
- doi: 10.1371/journal.pone.0272460
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 36044424 (PMC9432722) and Crossref's record, 2026-10-15: 19 records, 22 independent samples (N = 2,335); micro-breaks (10 minutes or less) raised vigor (d = .36) and reduced fatigue (d = .35); no significant effect on overall performance (d = .16), significant only for less demanding tasks; longer breaks, larger boosts; recovering from highly depleting tasks may need more than 10 minutes.

### biwer2023
- authors: Felicitas Biwer; Wisnu Wiradhany; Mirjam G. A. oude Egbrink; Anique B. H. de Bruin
- title: Understanding effort regulation: Comparing 'Pomodoro' breaks and self-regulated breaks
- year: 2023
- venue: British Journal of Educational Psychology 93(S2), pages 353–367
- doi: 10.1111/bjep.12593
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 36859717 and Crossref's record, 2026-10-15: 87 bachelor's and master's students of a Dutch university, one day of self-study; self-regulated breaks (n = 35) against 6 minutes after every 24 ("Pomodoro", n = 25) or 3 after every 12 (n = 27); self-regulating gave longer sessions and breaks, with more fatigue and distractedness and less concentration and motivation; no difference in mental effort or task completion; systematic breaks "appeared to have efficiency benefits (i.e., similar task completion in shorter time)".

### brunmair2019
- authors: Matthias Brunmair; Tobias Richter
- title: Similarity matters: A meta-analysis of interleaved learning and its moderators
- year: 2019
- venue: Psychological Bulletin 145(11), pages 1029–1052
- doi: 10.1037/bul0000209
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 31556629 and Crossref's record, 2026-10-15: 59 studies, 238 effect sizes in 158 samples; a moderate interleaving effect overall (g = 0.42), paintings 0.67, mathematical tasks 0.34; expository texts and tastes ambiguous; blocking better for words (g = −0.39); stronger effects for material more similar between categories.

### crede2010
- authors: Marcus Credé; Sylvia G. Roch; Urszula M. Kieszczynka
- title: Class Attendance in College
- year: 2010
- venue: Review of Educational Research 80(2), pages 272–295
- doi: 10.3102/0034654310362998
- status: checked
- checked against: the publisher's abstract as deposited with Crossref (the DOI's record), 2026-10-15: attendance correlated with class grades (k = 69, N = 21,195, ρ = .44) and GPA (k = 33, N = 9,243, ρ = .41), better than any other known predictor, including admission test scores, high school GPA, study habits and study skills; mandatory attendance had a small positive effect (k = 3, d = .21). The title is Crossref's; the publisher's page was not opened.

### camfield2014
- authors: David A. Camfield; Con Stough; Jonathon Farrimond; Andrew B. Scholey
- title: Acute effects of tea constituents L-theanine, caffeine, and epigallocatechin gallate on cognitive function and mood: a systematic review and meta-analysis
- year: 2014
- venue: Nutrition Reviews 72(8), pages 507–522
- doi: 10.1111/nure.12120
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 24946991 and Crossref's record, 2026-10-15: 11 randomised placebo-controlled studies; moderate effects in favour of caffeine with L-theanine in the first 2 hours after a dose on alertness and attentional switching accuracy, and to a lesser extent some attention measures; trends toward a greater change in effect size with the caffeine dose than with the L-theanine dose. PubMed's own page asked for cookies.

### drake2013
- authors: Christopher Drake; Timothy Roehrs; John Shambroom; Thomas Roth
- title: Caffeine Effects on Sleep Taken 0, 3, or 6 Hours before Going to Bed
- year: 2013
- venue: Journal of Clinical Sleep Medicine 9(11), pages 1195–1200
- doi: 10.5664/jcsm.3170
- status: checked
- checked against: the article in PubMed Central (PMC3805807) and the abstract in Europe PMC's record of PubMed 24235903, 2026-10-15: 400 mg of caffeine at bedtime, 3 or 6 hours before it, against a placebo, at home; each disrupted sleep significantly; objectively measured total sleep time fell by 1.1 to 1.2 hours in each caffeine condition; the diary's 41 minutes at 6 hours only approached significance (p = 0.08); 12 subjects completed the protocol.

### efsa2015
- authors: EFSA Panel on Dietetic Products, Nutrition and Allergies (NDA)
- title: Scientific Opinion on the safety of caffeine
- year: 2015
- venue: EFSA Journal 13(5), 4102
- doi: 10.2903/j.efsa.2015.4102
- status: checked
- checked against: the abstract in Semantic Scholar's record of the DOI, Crossref's record, and EFSA's topic page (efsa.europa.eu/en/topics/topic/caffeine), 2026-10-15: single doses up to 200 mg and habitual intakes up to 400 mg a day give no safety concerns for healthy non-pregnant adults; up to 200 mg a day in pregnancy; a single 100 mg dose may affect sleep duration and patterns in some adults, particularly close to bedtime (the topic page). The publisher's page (onlinelibrary.wiley.com) answered 403. EFSA's 2011 opinion on L-theanine's health claims (EFSA Journal 9(6), 2238) could not be read and is not cited.

### schroeder2013
- authors: Noah L. Schroeder; Olusola O. Adesope; Rachel Barouch Gilbert
- title: How Effective are Pedagogical Agents for Learning? A Meta-Analytic Review
- year: 2013
- venue: Journal of Educational Computing Research 49(1), pages 1–39
- doi: 10.2190/EC.49.1.a
- status: checked
- checked against: the publisher's abstract as deposited with Crossref (the DOI's record), 2026-10-15: 43 studies, 3,088 participants; pedagogical agents (on-screen characters that facilitate instruction) had a small but significant effect on learning; more beneficial for K-12 than post-secondary students; agents communicating with on-screen text helped more than narrating ones.

### bastani2025
- authors: Hamsa Bastani; Osbert Bastani; Alp Sungu; Haosen Ge; Özge Kabakcı; Rei Mariman
- title: Generative AI without guardrails can harm learning: Evidence from high school mathematics
- year: 2025
- venue: Proceedings of the National Academy of Sciences 122(26), e2422633122
- doi: 10.1073/pnas.2422633122
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 40560616 and Crossref's record, 2026-10-15: a field experiment giving nearly a thousand high-school maths students a GPT-4 tutor; with access, grades on practice problems rose 48 % ("GPT Base", a standard chat interface) and 127 % ("GPT Tutor", prompts designed to safeguard learning); once access was taken away, GPT Base students did 17 % worse than those who never had it, an effect largely mitigated by GPT Tutor's safeguards. A later correction (PNAS 122(34), e2518204122; PMC12403119) fixes one author's affiliation only.

### kestin2025
- authors: Greg Kestin; Kelly Miller; Anna Klales; Timothy Milbourne; Gregorio Ponti
- title: AI tutoring outperforms in-class active learning: an RCT introducing a novel research-based design in an authentic educational setting
- year: 2025
- venue: Scientific Reports 15, 17458
- doi: 10.1038/s41598-025-97652-6
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 40537565 (PMC12179260) and Crossref's record, 2026-10-15: a randomised controlled trial with college students; content through an AI tutor designed with the same pedagogical practices as the in-class active-learning lessons; students learned significantly more in less time with the tutor, and felt more engaged and motivated.

### ects2015
- authors: European Commission
- title: ECTS Users' Guide 2015
- year: 2015
- venue: Publications Office of the European Union, Luxembourg (ISBN 978-92-79-43559-1)
- doi: 10.2766/87192
- status: checked
- checked against: the guide's PDF, its text read on 2026-10-21. Page 10 (the PDF's): a full-time academic year is 60 credits and in most cases 1,500 to 1,800 hours of work, "which means that one credit corresponds to 25 to 30 hours of work", a typical workload that varies by student. Page 57: the course catalogue's "information on individual educational components" lists code, title, type, cycle, year, semester, number of ECTS credits, lecturers, learning outcomes, mode of delivery, prerequisites and co-requisites, course content, recommended or required reading, planned learning activities and teaching methods, assessment methods and criteria, and language of instruction. The guide recommends these items; it fixes neither their order nor their layout.

### karpicke2008
- authors: J. D. Karpicke; H. L. Roediger
- title: The critical importance of retrieval for learning
- year: 2008
- venue: Science 319(5865), pages 966–968
- doi: 10.1126/science.1152408
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 18276894 (authors, journal, volume, issue, pages, DOI), 2026-10-22: students learned foreign language vocabulary; once a word was produced correctly it was repeatedly studied but dropped from testing, repeatedly tested but dropped from study, or dropped from both; repeated studying after learning had no effect on delayed recall, repeated testing produced a large positive effect; students' predictions of their performance were uncorrelated with actual performance. The full text was not read.

### schultz1997
- authors: W. Schultz; P. Dayan; P. R. Montague
- title: A neural substrate of prediction and reward
- year: 1997
- venue: Science 275(5306), pages 1593–1599
- doi: 10.1126/science.275.5306.1593
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 9054347 (authors, journal, volume, issue, pages, DOI), 2026-10-22: behavioural experiments suggest learning is driven by changes in the expectations about future salient events such as rewards; physiological work identified dopaminergic neurons in the primate whose fluctuating output apparently signals changes or errors in the predictions of future salient and rewarding events; the findings are understood through quantitative theories of adaptive optimizing control. The full text was not read.

### gruber2014
- authors: M. J. Gruber; B. D. Gelman; C. Ranganath
- title: States of curiosity modulate hippocampus-dependent learning via the dopaminergic circuit
- year: 2014
- venue: Neuron 84(2), pages 486–496
- doi: 10.1016/j.neuron.2014.08.060
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 25284006 (authors, journal, volume, issue, pages, DOI), 2026-10-22: in functional MRI, in immediate and one-day-delayed memory tests, participants remembered better the information they were curious about and incidental material learned during states of high curiosity; activity in the midbrain and the nucleus accumbens was enhanced during high curiosity; individual differences in the curiosity-driven benefit for incidental material went with anticipatory activity in the midbrain and hippocampus and their functional connectivity; a link with the mechanisms of extrinsic reward motivation is suggested. The number of participants is not in the abstract; the full text was not read.

### adcock2006
- authors: R. A. Adcock; A. Thangavel; S. Whitfield-Gabrieli; B. Knutson; J. D. E. Gabrieli
- title: Reward-motivated learning: mesolimbic activation precedes memory formation
- year: 2006
- venue: Neuron 50(3), pages 507–517
- doi: 10.1016/j.neuron.2006.03.036
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 16675403 (authors, journal, volume, issue, pages, DOI), 2026-10-22: in event-related fMRI, cues signalled a high- or low-value monetary reward for memorising an upcoming scene; tested 24 hr after the scan, subjects were significantly more likely to remember scenes that followed high-value cues; high-reward cues before remembered scenes activated the ventral tegmental area, nucleus accumbens and hippocampus; greater activation predicted better memory; consistent with reward motivation promoting memory formation through dopamine release in the hippocampus before learning. The full text was not read.

### yancey2020
- authors: K. P. Yancey; B. Settles
- title: A sleeping, recovering bandit algorithm for optimizing recurring notifications
- year: 2020
- venue: Proceedings of the 26th ACM SIGKDD Conference on Knowledge Discovery and Data Mining (KDD '20), 9 pages
- doi: 10.1145/3394486.3403351
- status: checked
- checked against: the paper's PDF from research.duolingo.com (title, authors, ACM reference format, DOI, abstract and introduction), 2026-11-16: Duolingo's daily practice reminders are built from pools of hand-written templates; "fresh" templates, not recently seen, tend to have more impact on behaviour, so a bandit must also vary the templates a user sees over time; their Recovering Difference Softmax Algorithm optimised millions of daily reminders and led to a 0.5 % increase in total daily active users and a 2 % increase in new user retention over a strong baseline. A company's own study of its own app; the rest of the paper was not read.

### patall2008
- authors: E. A. Patall; H. Cooper; J. C. Robinson
- title: The effects of choice on intrinsic motivation and related outcomes: a meta-analysis of research findings
- year: 2008
- venue: Psychological Bulletin 134(2), pages 270–300
- doi: 10.1037/0033-2909.134.2.270
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 18298272 (authors, journal, volume, issue, pages, DOI), 2026-10-22: a meta-analysis of 41 studies with children and adults; providing choice enhanced intrinsic motivation, effort, task performance and perceived competence, among other outcomes; the effect on intrinsic motivation was stronger for instructionally irrelevant choices than for choices between activities, versions of a task, rewards or instructionally relevant options, when 2 to 4 successive choices were given, when no rewards followed, and for children compared to adults. The full text was not read.

### deslauriers2019
- authors: L. Deslauriers; L. S. McCarty; K. Miller; K. Callaghan; G. Kestin
- title: Measuring actual learning versus feeling of learning in response to being actively engaged in the classroom
- year: 2019
- venue: Proceedings of the National Academy of Sciences 116(39), pages 19251–19257
- doi: 10.1073/pnas.1821936116
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 31484770 (authors, journal, volume, issue, pages, DOI), 2026-10-22: in large introductory college physics courses, students randomly assigned to active instruction learned more than those in passive lectures by experienced, highly rated instructors, with identical content and handouts, but their perception of learning was lower; students took the increased cognitive effort of active learning to signify poorer learning. The full text was not read.

### kornell2008
- authors: Nate Kornell; Robert A. Bjork
- title: Learning concepts and categories: is spacing the "enemy of induction"?
- year: 2008
- venue: Psychological Science 19(6), pages 585–592
- doi: 10.1111/j.1467-9280.2008.02127.x
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 18578849 (authors, journal, volume, issue, pages, DOI) and Crossref's record (the authors' first names), 2026-10-22: participants studied paintings by different artists, each artist's paintings shown consecutively (massed) or interleaved with other artists' (spaced), then judged new paintings; induction profited from spacing, even though massing created a sense of fluent learning: participants rated massing as more effective than spacing, even after their own test performance had shown the opposite. The full text was not read.

### eisenberger1992
- authors: Robert Eisenberger
- title: Learned industriousness
- year: 1992
- venue: Psychological Review 99(2), pages 248–267
- doi: 10.1037/0033-295X.99.2.248
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 1594725 (author, journal, volume, issue, pages, DOI) and Crossref's record (the author's first name), 2026-10-22: research with animals and humans indicates that rewarded effort contributes to durable individual differences in industriousness; it is proposed that reinforcement for increased performance conditions reward value to the sensation of high effort, reducing effort's aversiveness, and generalises across behaviours; applications to self-control, moral development and education are described. A review proposing a theory; the full text was not read.

### inzlicht2018
- authors: Michael Inzlicht; Amitai Shenhav; Christopher Y. Olivola
- title: The Effort Paradox: Effort Is Both Costly and Valued
- year: 2018
- venue: Trends in Cognitive Sciences 22(4), pages 337–349
- doi: 10.1016/j.tics.2018.01.007
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 29477776 (authors, journal, volume, issue, pages, DOI) and Crossref's record (the authors' first names), 2026-10-22: effort is costly and, when given a choice, humans and other animals tend to avoid it; the review argues that effort can also add value: the same outcomes can be more rewarding when more effort is applied, and options are sometimes chosen because they require effort. A review; the full text was not read.

### sisk2018
- authors: Victoria F. Sisk; Alexander P. Burgoyne; Jingze Sun; Jennifer L. Butler; Brooke N. Macnamara
- title: To What Extent and Under Which Circumstances Are Growth Mind-Sets Important to Academic Achievement? Two Meta-Analyses
- year: 2018
- venue: Psychological Science 29(4), pages 549–571
- doi: 10.1177/0956797617739704
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 29505339 (authors' surnames and initials, journal, volume, issue, pages, DOI), 2026-10-22: a first meta-analysis (k = 273, N = 365,915) of the relationship between mind-set and academic achievement, and a second (k = 43, N = 57,155) of mind-set interventions; overall effects were weak for both; some results suggested that students with low socioeconomic status or academically at risk might benefit from mind-set interventions. The authors' first names come from Crossref's record of the DOI; the full text was not read.

### masicampo2011
- authors: E. J. Masicampo; Roy F. Baumeister
- title: Consider it done! Plan making can eliminate the cognitive effects of unfulfilled goals
- year: 2011
- venue: Journal of Personality and Social Psychology 101(4), pages 667–683
- doi: 10.1037/a0024192
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 21688924 and Crossref's record of the DOI (authors, journal, volume, issue, pages), 2026-11-18: unfulfilled goals persisted in the mind; in several studies they caused intrusive thoughts during an unrelated reading task, made goal-related words more accessible and lowered performance on an unrelated anagram task; letting participants make specific plans for those goals eliminated these effects; the abstract concludes that committing to a specific plan may free cognitive resources for other pursuits. The abstract gives no sample sizes; the full text (subscription) was not read.

### scullin2018
- authors: Michael K. Scullin; Madison L. Krueger; Hannah K. Ballard; Natalya Pruett; Donald L. Bliwise
- title: The effects of bedtime writing on difficulty falling asleep: A polysomnographic study comparing to-do lists and completed activity lists
- year: 2018
- venue: Journal of Experimental Psychology: General 147(1), pages 139–146
- doi: 10.1037/xge0000374
- status: checked
- checked against: the abstract in Europe PMC's record of PubMed 29058942 (PMC5758411) and Crossref's record of the DOI, 2026-11-18: 57 healthy young adults (18–30) wrote for 5 minutes before overnight polysomnography in a sleep laboratory, randomly assigned to write a to-do list of tasks for the next few days or a list of tasks completed in the previous few days; those who wrote a to-do list fell asleep significantly faster; the more specifically they wrote it, the faster they fell asleep. One night in a laboratory; the full text was not read.

The entries below are what a pause of the focus timer rests on (DECISIONS.md D323), looked up on 2026-12-24.

### kang2019
- authors: Sanghoon Kang; Terri R. Kurtzberg
- title: Reach for your cell phone at your own risk: The cognitive costs of media choice for breaks
- year: 2019
- venue: Journal of Behavioral Addictions 8(3), pages 395–403
- doi: 10.1556/2006.8.2019.21
- status: checked
- checked against: the abstract in PubMed 31418586 (PMC7044622) and Crossref's record, 2026-12-24: 414 participants solved anagrams on paper or on a computer; three of four randomly assigned conditions took a break halfway (choosing items for a hypothetical shopping list) on a cell phone, a larger computer screen or paper, the fourth none; the break on a phone "did not allow brain to recharge as effectively as the other types of breaks", in how long the second half took and in how many anagrams were solved. The full text was not read.

### weng2025
- authors: Linman Weng; Jing Yu; Zhangwei Lv; Shiyan Yang; Simon Theodor Jülich; Xu Lei
- title: Effects of wakeful rest on memory consolidation: A systematic review and meta-analysis
- year: 2025
- venue: Psychonomic Bulletin & Review 32(5), pages 1937–1968
- doi: 10.3758/s13423-025-02665-x
- status: checked
- checked against: the abstract in PubMed 40087245 and Crossref's record, 2026-12-24: 37 studies, 63 experiments, 82 comparisons; quiet rest after learning helped memory (Hedges's g = 0.448, 95 % CI 0.339 to 0.557), still after 7 days (g = 0.270, CI 0.024 to 0.516); older adults gained more than younger ones; how long the rest was, eyes open or closed, the light and the posture did not seem to matter. A second meta-analysis (Parra, Zhang and Radvansky, doi 10.3758/s13423-025-02778-3, PubMed 41540313, read the same day) has 51 studies and says that many found nothing, "particularly in healthy young adult populations". The full texts were not read.

### randolph2017
- authors: Derek D. Randolph; Patrick J. O'Connor
- title: Stair walking is more energizing than low dose caffeine in sleep deprived young women
- year: 2017
- venue: Physiology & Behavior 174, pages 128–135
- doi: 10.1016/j.physbeh.2017.03.013
- status: checked
- checked against: the abstract in PubMed 28302573 and Crossref's record, 2026-12-24: 18 college women sleeping less than 45 hours a week; 10 minutes of low-to-moderate stair walking raised the feeling of vigor right after more than 50 mg of caffeine or a placebo did; working memory, sustained attention, reaction time and motivation did not differ; the effect was transient. The full text was not read.

### edmonds2013
- authors: Caroline J. Edmonds; Rosanna Crombie; Mark R. Gardner
- title: Subjective thirst moderates changes in speed of responding associated with water consumption
- year: 2013
- venue: Frontiers in Human Neuroscience 7, article 363
- doi: 10.3389/fnhum.2013.00363
- status: checked
- checked against: the abstract in PubMed 23874283 (PMC3712897), 2026-12-24: 34 participants tested twice after nothing to eat or drink since the evening before, once with 500 ml of water offered and once without; simple reaction times were faster with water, only for those who felt rather thirsty. The full text was not read.

### balban2023
- authors: Melis Yilmaz Balban; Eric Neri; Manuela M. Kogon; Lara Weed; Bita Nouriani; Booil Jo; Gary Holl; Jamie M. Zeitzer; David Spiegel; Andrew D. Huberman
- title: Brief structured respiration practices enhance mood and reduce physiological arousal
- year: 2023
- venue: Cell Reports Medicine 4(1), article 100895
- doi: 10.1016/j.xcrm.2022.100895
- status: checked
- checked against: the abstract in PubMed 36630953 (PMC9873947), 2026-12-24: a remote randomised controlled study (NCT05304000), 5 minutes a day for a month of one of three ways to breathe or of mindfulness meditation; breathwork, especially cyclic sighing with its long breaths out, improved mood and slowed breathing more than meditation (p < 0.05). It is a month of daily practice, not one pause. The full text was not read.

### johnson2022
- authors: Katherine A. Johnson; Annabelle Pontvianne; Vi Ly; Rui Jin; Jonathan Haris Januar; Keitaro Machida; Leisa D. Sargent; Kate E. Lee; Nicholas S. G. Williams; Kathryn J. H. Williams
- title: Water and Meadow Views Both Afford Perceived but Not Performance-Based Attention Restoration: Results From Two Experimental Studies
- year: 2022
- venue: Frontiers in Psychology 13, article 809629
- doi: 10.3389/fpsyg.2022.809629
- status: checked
- checked against: the abstract in Europe PMC's record and Crossref's record, 2026-12-24: two studies (n = 68 and n = 186); 40 seconds of a meadow, an ocean or a city; both natural pictures felt more restorative than the city, and which one was seen made no difference to sustained attention. The same group had found fewer slips after 40 seconds of a green roof than of a concrete one (Lee et al. 2015, doi 10.1016/j.jenvp.2015.04.003, its abstract not read at the source), so the app says how people felt, not that they did better. The full text was not read.

### richland2009
- authors: Lindsey E. Richland; Nate Kornell; Liche Sean Kao
- title: The pretesting effect: do unsuccessful retrieval attempts enhance learning?
- year: 2009
- venue: Journal of Experimental Psychology: Applied, 15(3), pages 243–257
- doi: 10.1037/a0016496
- status: checked
- checked against: PubMed's record and abstract (PMID 19751074), 2026-12-25: five experiments with an essay on vision; being asked about it before reading improved the final test more than a longer reading did, counting only the items not answered at first.

### mcdaniel2009
- authors: Mark A. McDaniel; Daniel C. Howard; Gilles O. Einstein
- title: The read-recite-review study strategy: effective and portable
- year: 2009
- venue: Psychological Science, 20(4), pages 516–522
- doi: 10.1111/j.1467-9280.2009.02325.x
- status: checked
- checked against: PubMed's record and abstract (PMID 19320858), 2026-12-25: on passages of facts, more recalled than after rereading or note-taking, at once and a week later; on longer, more complex ones, better than rereading in multiple choice and problem solving, and equal to note-taking in less time.

### vasilev2018
- authors: Martin R. Vasilev; Julie A. Kirkby; Bernhard Angele
- title: Auditory Distraction During Reading: A Bayesian Meta-Analysis of a Continuing Controversy
- year: 2018
- venue: Perspectives on Psychological Science, 13(5), pages 567–597
- doi: 10.1177/1745691617747398
- status: checked
- checked against: PubMed's record and abstract (PMID 29958067), 2026-12-25: 65 studies; background noise, speech and music each had a small but reliable detrimental effect on reading, speech that can be understood and music with words the biggest. The full text was not read.

### nigg2024
- authors: Joel T. Nigg; Alisha Bruton; Michael B. Kozlowski; Jeanette M. Johnstone; Sarah L. Karalunas
- title: Systematic Review and Meta-Analysis: Do White Noise or Pink Noise Help With Task Performance in Youth With Attention-Deficit/Hyperactivity Disorder or With Elevated Attention Problems?
- year: 2024
- venue: Journal of the American Academy of Child and Adolescent Psychiatry, 63(8), pages 778–788
- doi: 10.1016/j.jaac.2023.12.014
- status: checked
- checked against: PubMed's record and abstract (PMID 38428577), 2026-12-25: on laboratory tasks, a small benefit with ADHD or many of its symptoms (13 studies, 335 people, g = 0.249) and a small harm without (11 studies, g = −0.212); no study of brown noise was found. The full text was not read.

### bell2019
- authors: Raoul Bell; Laura Mieth; Jan Philipp Röer; Axel Buchner
- title: Effects of Auditory Distraction on Face Memory
- year: 2019
- venue: Scientific Reports, 9, article 10185
- doi: 10.1038/s41598-019-46641-7
- status: checked
- checked against: PubMed's record and abstract (PMID 31308413), 2026-12-25: faces learned while ignoring speech were recognised less than in quiet, and speech that changes disrupted more than speech that repeats itself, played backwards too. The full text was not read.

### yang2023
- authors: Chunliang Yang; Jiaojiao Li; Wenbo Zhao; Liang Luo; David R. Shanks
- title: Do Practice Tests (Quizzes) Reduce or Provoke Test Anxiety? A Meta-Analytic Review
- year: 2023
- venue: Educational Psychology Review, 35(3), article 87
- doi: 10.1007/s10648-023-09801-w
- status: checked
- checked against: the abstract on the publisher's page (link.springer.com) and Crossref's record (authors, journal, volume, issue, article), 2027-01-02: 24 studies, 25 effects, 3,374 participants; practice tests reduced test anxiety to a medium extent (g = -0.52), with minimal evidence of publication bias; easy ones tended to do so more than difficult ones, and quizzes may themselves be more stressful than other learning activities. The full text was not read.

### mihaylova2025
- authors: Mariela Mihaylova; Marie Zocca; Matthias Kliegel; Nicolas Rothen
- title: Does Retrieval Practice Protect Memory Against Stress? A Meta-Analysis
- year: 2025
- venue: Swiss Psychology Open, 5(1), article 6
- doi: 10.5334/spo.101
- status: checked
- checked against: the abstract in OpenAlex's record of the DOI (authors, journal, volume, issue, article), 2027-01-02: a registered report, k = 10, n = 908; under stress, retrieval practice did better than restudy (g = 0.45, 95 % CI 0.17 to 0.72), with significant heterogeneity and a moderate risk of bias. The full text was not read.
