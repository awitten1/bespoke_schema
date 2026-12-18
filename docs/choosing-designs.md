# Choosing designs

Evaluation gives a pool of structures with sizes, and query options with times. This page covers how
those become a tradeoff curve. Proposals that already contain complete designs, such as the language
model's, skip to [the score](#the-score). The code is in `src/bespoke_schema/optimize/` and never touches the
database.

## Finding the fastest design under a limit

`selector.py` solves a small integer program, a kind of puzzle that a solver can answer exactly:

```
minimize     total weighted query time
such that    each template uses exactly one query option
             every structure an option requires is kept
             every projection and index has its host table
             every base table is kept
             total storage is within the limit
```

If two designs are equally fast, the smaller one wins.

## From one design to a curve

`frontier.py` solves this for 20 limits, from the size of the base tables alone up to 3x that size. It
then drops any design that another one matches or beats on both storage
and time. What is left is the **predicted** curve.

## Why designs are verified

Structures were measured separately, but in a real design they exist together and can affect each other.
Predictions can therefore be wrong. The most promising designs are built in full, checked and timed
again. **Only these verified results appear on the final curve.**

## The score

To compare whole curves we use one number, the **hypervolume**: the area between the curve and a corner
at 3x the original storage and 1x the original time.

- The original design scores 0, and higher is better.
- Both axes are logarithmic, so halving the time is worth the same whether it goes from 100 to 50 ms or
  from 10 to 5 ms.

For a single design, the score is `ln(3 / storage ratio) x ln(1 / time ratio)`. With 1.15x the storage
and 0.20x the time, that is about 1.5.

Designs that are slower than the original, or that use more than 3x its storage, add nothing to the
score.
