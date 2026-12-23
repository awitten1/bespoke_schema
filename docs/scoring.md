# Scoring designs

Every submitted design is built in full, checked and timed. **Only these measured results appear on
the tradeoff curve.** This page covers how they become a curve and a score. The code is in
`src/bespoke_schema/optimize/frontier.py` and never touches the database.

## The curve

Each measured design is compared with the original design, measured at about the same time. That
gives two ratios: its storage and its total query time, relative to the original.

The curve keeps every design that no other design matches or beats on both storage and time. Designs
with a wrong answer, or that could not be built, are left out.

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
