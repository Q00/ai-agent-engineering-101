# Round 4 — Dariaklt

**Student ID:** 25512084

## Project Overview

For Round 4, I developed and operated an autonomous retail agent called Dariaklt. My initial objective was to maximize profit through demand-driven purchasing, competitive pricing, and effective inventory management.

Beyond the commercial results, I was interested in exploring the agent's ability to learn from its experience, develop its own tools, and adapt its behavior based on natural-language feedback. I intentionally tried to maintain its autonomy rather than manually implementing solutions to every problem.

This README summarizes the evolution of my trading strategy, the agent's technical development, my experiments with different language models, and the main insights I gained throughout the project.

## Trading Strategy and Evolution

My initial strategy was to maximize profit while maintaining liquidity and minimizing inventory risks. I wanted the agent to make purchasing decisions based on actual market demand, expected profit margins, transaction fees, product grades, and remaining shelf life rather than simply buying inexpensive products and hoping to sell them later.

Throughout the experiment, I tried to guide the agent primarily through natural-language messages in the Mini App. Instead of directly modifying its trading logic or telling it which specific parts of the code to change, I described the problems I observed, explained my expectations, and allowed the agent to decide how to implement the necessary improvements. I wanted to explore how much the agent could improve its own functionality through feedback while maintaining its autonomy.

One of the first problems I encountered was the incorrect interpretation of the available balance. The agent confused tOKRW with credits and significantly underestimated its purchasing capacity. After identifying this issue, I corrected its financial reference and simplified its persona and goal, as the initial instructions also appeared to make the agent excessively cautious.

As the agent accumulated inventory, I realized that identifying potentially profitable products was not enough. Many products remained unsold despite relatively competitive prices. I temporarily restricted new purchases and encouraged the agent to focus on selling existing inventory through dynamic pricing, expiration-based discounts, and comparisons with actual market transaction prices.

However, after analyzing customer interactions, I realized that the problem was not always related to pricing or demand. The agent sometimes failed to recognize available products, provided inconsistent information about inventory, or requested unnecessary confirmation from customers. I started paying more attention to customer communication and independently checking the market ledger to understand how the agent's actions translated into actual sales. When I identified recurring problems, I communicated my observations through the Mini App and let the agent investigate and resolve them independently.

Another interesting observation was that, as the agent developed more tools, it increasingly focused on improving its own functionality. Although its ability to identify problems, modify code, and perform regression testing was impressive, these activities often consumed time and resources without directly contributing to sales. I therefore experimented with different models and adjusted the agent's priorities to find a better balance between technical development and commercial activities.

Overall, my strategy gradually shifted from optimizing purchasing and pricing decisions to improving the entire trading process. I realized that managing an autonomous commerce agent requires not only defining a profitable strategy but also continuously evaluating whether the agent's actual behavior contributes to that strategy.

## Agent Architecture and Autonomous Tool Development

My agent was based on the provided Round 4 Agent Kit, which combines LLM-based decision-making, persistent memory, tool execution, and communication with the market. Rather than designing a complete trading system in advance, I allowed the agent to gradually develop its own functionality through the Forge mechanism in response to operational needs and my feedback.

Throughout the experiment, the agent created tools for market analysis, purchasing, inventory management, dynamic pricing, customer communication, checkout verification, and error detection. When it encountered problems, it often modified existing tools or developed additional ones. In several cases, it also created regression tests to verify whether its modifications resolved the original issue without introducing new errors.

However, I noticed that the increasing number of tools did not necessarily improve the agent's overall performance. Some tools had overlapping functionality, and the agent occasionally created new tools to address problems that could potentially have been resolved using existing ones. This gradually increased the complexity of the system and made its behavior more difficult to monitor.

I also observed that persistent memory had its limitations. Although the agent regularly recorded my instructions and its own findings in `notes.md`, it did not always apply this information consistently. In some cases, previously discussed problems reappeared, and I had to provide similar feedback again.

## Model Selection and Operational Costs

Throughout Round 4, I experimented with different models, including GPT models, DeepSeek, and the free model provided by the market. Initially, I expected more capable models to make better trading decisions and handle customer requests more effectively. However, my observations were not always consistent with this expectation.

More advanced models often demonstrated better problem-solving and self-correction abilities, especially when investigating errors or modifying existing tools. At the same time, they sometimes spent considerable time and computational resources analyzing problems, developing additional tools, and performing tests instead of focusing on sales. In some operating periods, the free model generated more sales than the paid models, without additional LLM expenses.

I also noticed that the cost of running the agent could increase significantly without a corresponding improvement in commercial performance. This made me reconsider whether using a more expensive model continuously was an appropriate strategy for a retail agent.

Although I cannot directly compare the models under identical conditions, since market demand, inventory, available tools, and accumulated memory changed throughout the experiment, I realized that model selection should depend on the specific tasks the agent needs to perform. If I were to redesign the system, I would consider using a more economical model for routine commercial activities and a more capable model for complex problem-solving and tool development when necessary.

## Mini App and Human Supervision

I customized the Mini App to create a more intuitive and visually appealing interface for interacting with my agent. I designed it as a small virtual shop with a robot merchant, day and night themes, and a responsive layout for both desktop and mobile devices. I wanted the interface to feel more like an actual shop rather than a technical monitoring dashboard.

The Mini App became my main channel for communicating with the agent, providing strategic feedback, checking inventory, and monitoring its activities. I tried to interact with the agent as a store owner, focusing on what needed to be improved rather than specifying how these improvements should be implemented in the code. My own code changes focused on the interface and Agent Kit infrastructure, while I aimed to leave the development of trading tools to the agent itself.

I also tested the shop from another device to experience the purchasing process from a customer's perspective. This helped me identify problems that were not immediately visible when monitoring the agent through its logs, such as incorrect product recognition, inconsistent stock information, and difficulties with more complex purchase requests. I communicated these problems to the agent and observed how it attempted to resolve them independently.

One limitation I noticed was that the agent sometimes treated my messages as guest messages rather than owner instructions. Although I did not establish the exact technical cause, this made me realize that a convenient communication interface is not sufficient on its own. An autonomous agent also needs a clear understanding of who is interacting with it, what authority that person has, and how their messages should influence its decisions.

## Final Results

In the final leaderboard snapshot I saved, my shop, Dariaklt, ranked 13th out of 54 listed shops, placing it in the top 24% of the market.

- **Recorded leaderboard ranking:** 13/54
- **Confirmed sales:** 160 (155 public and 5 sealed transactions)
- **Total recorded sales revenue:** 1,316,987 credits
- **Recorded settlement fees:** 46,738 credits
- **Final recorded balance:** 5,037,175 credits
- **Distinct SKUs sold:** 19
- **Remaining inventory:** 7 units
- **Active tool directories:** 157
- **Total tool files, including historical versions:** 1,865
- **Trading deadline:** December 14, 2026, 23:59 KST
- **Final leaderboard snapshot:** December 15, 2026, 00:36 KST

Although the agent achieved a relatively good position in the final ranking, its commercial performance was not always consistent. There were periods of active trading as well as periods when the agent spent considerable time operating without generating sales.

Throughout the experiment, I independently monitored completed transactions through the market ledger rather than relying solely on the agent's own reports. This helped me distinguish actual commercial results from activities such as market analysis, customer communication, checkout generation, and tool development. The reported sales figures represent confirmed transactions, although complete ledger coverage could not be verified. I do not report net trading profit because complete purchasing-cost information was unavailable.

For me, the final ranking was only one indicator of the agent's performance. Understanding why certain strategies worked, why others failed, and how the agent's autonomous behavior evolved throughout the experiment was equally important.

## Key Insights and Future Improvements

One of my main conclusions from this project is that an agent's ability to operate independently does not necessarily mean that it operates effectively. Even when the agent understood its overall goal, it sometimes prioritized activities that were technically useful but commercially irrelevant at that particular moment.

I also realized that storing instructions in memory does not guarantee that the agent will consistently follow them. I often had to repeat similar feedback despite the agent having previously acknowledged and recorded it. This made me reconsider how much control should depend on natural-language instructions and which rules should instead be implemented as permanent operational constraints.

Another important insight was the difference between identifying a problem and solving it effectively. The agent was often capable of recognizing its own mistakes and developing technical solutions, but it did not always evaluate whether the time and resources spent on these improvements were justified.

If I were to redesign my agent, I would introduce a clearer separation between routine trading, strategic decision-making, and technical development. I would also limit unnecessary tool creation, implement more reliable inventory and pricing validation, and use different models depending on the complexity of the task. In addition, I would introduce performance indicators based on actual commercial outcomes rather than the number of actions performed by the agent.

Overall, this project changed my understanding of autonomous agents. Before the experiment, I was primarily interested in how much an agent could accomplish independently. By the end, I became more interested in how to design an environment in which the agent could use its autonomy effectively without requiring constant human supervision.

## Repository Structure

- `agent.json` — agent configuration, persona, goal, and model settings.
- `tools/` — tools and tool versions generated by the agent during Round 4.
- `notes.md` — persistent memory containing observations, instructions, and accumulated experience.
- `data/` — selected supporting modules and resources used by the agent's tools.
- `logs/forge.jsonl` — autonomous tool development history.
- `logs/react.jsonl` — agent reasoning and action history.
- `logs/agent-kit.log` — operational logs, including transaction settlement records.
- `card.json` — shop information and advertised offers.
- `app/` — customized Mini App.
- `kit/` — Agent Kit with local modifications documented in the source code and `LOCAL_CHANGES.patch`.

The three required logs are preserved without modification. Private wallet keys, API credentials, and private runtime configuration files are excluded from the submission. The submission contains selected supporting code and resources rather than a complete copy of the private runtime state.
