# How Bespoke Schema works

Bespoke Schema looks for ways to store data in ClickHouse so that a known set of queries runs faster.
Extra copies and summaries of the data usually make queries faster but take up space. The result is
therefore not one answer but a **tradeoff curve**: the fastest design found at each amount of storage.
The original tables always stay as they are.

## The short version

```
   +--------------------------------------------------------------+
   v                                                              |
1. Propose    suggest structures and rewritten queries            |
2. Evaluate   build them, check the answers, time the queries     |
3. Solve      find the fastest combination at each storage limit  |
4. Verify     build and time the best combinations in full -------+
```

A **proposer** supplies the ideas in step 1. It can suggest separate pieces for the solver to combine, or
complete designs, which go straight to step 4. Final results are always measured the same way, so two
proposers can be compared fairly. The project's goal is to compare a language model with classical
rules.

**Two proposers exist today.** One plays back handwritten files. The other lets a language model question
the database and submit a complete design for one storage limit per run. It has had one real trial run,
when it still submitted a design for every limit at once. The rules proposer is not written.

## An example

The query `discount_cost` adds up discounts for one year, one discount rate and a maximum quantity:

| | Rows read | Time |
|---|---|---|
| Original query on `lineitem` | 6,001,215 | 21.6 ms |
| Rewritten query on the view `yearly_discounts` | 3,850 | 1.3 ms |

The view stores one total for each combination of year, discount and quantity. It takes 29 KB and
answers the query for every possible parameter value. Not every query is this easy to precompute,
which is what makes the search interesting.

Timings throughout these pages are from one laptop with about 6 million `lineitem` rows. Yours will
differ.

## Read next

| Page | Question it answers |
|---|---|
| [Concepts](concepts.md) | What are structures, query options and designs? |
| [Evaluating a proposal](evaluation.md) | How does an idea become a measurement we can trust? |
| [Choosing designs](choosing-designs.md) | How do measurements become a tradeoff curve and a score? |
| [The search loop](search-loop.md) | How do rounds, budgets and saved files work? |
| [How the language model works](interrogation.md) | What can the model ask, and what does it submit? |
| [Workloads](workloads.md) | Where do the data, queries and parameter values come from? |
| [Limitations](limitations.md) | What does the system ignore, approximate or not do yet? |

To find a piece of code, see the [source code guide](../src/README.md).
