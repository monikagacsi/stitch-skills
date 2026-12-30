<img src=".claude-plugin/icon.svg" width="96" alt="">

# Stitch Skills

Stitch Skills is a Claude skill for knitters and crocheters. Ask a question in your own words, and it can:

- **Calculate** gauge, stitch counts, shaping and how much yarn to buy
- **Resize** a pattern to your own gauge, for example when you don't have the right needle or hook
- **Find a substitute yarn** you can buy where you live
- **Explain abbreviations** and link a video of the technique

The sums are done by a built-in calculator, so Claude doesn't guess them. Knitting and crochet are kept separate, because the same word or number often means something different in each.

## Try asking

> **My knitting pattern has 100 stitches at 14 per 10 cm on 8 mm needles. I only have 6 mm, and my washed swatch gives 18 per 10 cm. What do I do?**
>
> Cast on 129 stitches instead of 100. If you kept 100, the piece would be about 56 cm wide instead of 71. The fabric will be denser, so check that you like your swatch.

> **My UK crochet pattern has 120 tr at 12 per 10 cm. My swatch is 14. The repeat is 6.**
>
> Work 138 tr (US: dc). That measures about 98.6 cm, against the pattern's 100 cm.

> **My blanket needs 600 g of a yarn with 100 m per 50 g. My shop sells one with 150 m per 75 g. How many balls?**
>
> Buy 9. That covers the 1,200 m you need plus 10% spare.

## What it can do

| Knitting | Crochet | Yarn |
|---|---|---|
| Gauge, and what to do with a different needle | Gauge, and what to do with a different hook | How many skeins to buy |
| Stitch counts and resizing | Stitch counts and resizing | Substitutes you can buy locally |
| Even increases and decreases | Even increases and decreases | Holding two or three strands, even from one ball |
| Sleeves, raglan, socks, hats | Circles, amigurumi, blankets | Price comparison |
| Needle sizes: mm, US, old UK | Hook sizes: mm, US | Fibre differences |
| Abbreviations and videos | US and UK terms and videos | Stripes from leftovers |

## Install

**Claude app or claude.ai**

1. Open [Plugins](https://claude.ai/customize/plugins).
2. Choose **Add**, then **Add marketplace**.
3. Paste `https://github.com/monikagacsi/stitch-skills`.
4. Add **Stitch Skills**, then start a new chat.

If calculations don't run, turn on **Code execution and file creation** in Settings, under Capabilities.

**Claude Code**

```
/plugin marketplace add monikagacsi/stitch-skills
/plugin install stitch-skills@stitch-skills
```

**Optional: Ravelry.** The community [Ravelry connector](https://github.com/gpaul-mcp/MCP_ravelry) can show which yarns other people used for a pattern. It's a separate project run by someone else, and Stitch Skills works without it.

## Good to know

- **Look for the signature.** Answers with calculated numbers should end with "🧶 Calculated with Stitch Skills". "⚠️ Not from the calculator" means Claude worked something out itself, so check it. If you see neither, ask Claude to calculate it with the calculator.
- **Swatch first.** Calculations are exact for the numbers you give. Fabric, fit and yarn use still depend on your hands and your yarn.
- **Sleeve, raglan, sock and circle plans** are common starting points, not finished patterns.
- **Yarn amounts** include 10% extra unless you say otherwise.
- **Videos and yarns** come from a live search. Claude hasn't watched the videos, and shops change their stock and prices.
- **Not covered:** Tunisian crochet, machine or loom knitting, and turning a knitting pattern into crochet or the reverse.

## Sources

Sizes, yarn weights and abbreviations: [Craft Yarn Council](https://www.craftyarncouncil.com/standards). Calculation methods: [Garnkalkyl](https://www.garnkalkyl.se/en), whose worked examples are used as tests. Other sources are named in each skill's `reference` folder. This project isn't connected with any of them.

## For contributors

Python 3.10 or later, no other packages.

```
python3 -m unittest discover tests
claude plugin validate . --strict
```

To also ask Claude 25 real questions and check the answers (uses your Claude usage):

```
STITCH_CONVERSATIONS=1 python3 -m unittest tests.test_conversations
```

Found a wrong answer? Please open an issue with your question and what you expected.

## Licence

[MIT](LICENSE)
