# Predicting the current where nobody measures it

*Libramer, 24 December 2026*

A buoy measures the current where it drifts. A sailor needs it everywhere. Can a calculation be tuned on a few hundred buoys, then trusted where none has ever been? We built a trial to find out, and did our best to prove our own method wrong.

**In short**

- We removed each buoy from the tuning, with all its neighbours, before predicting what it had measured. Even with no buoy left within 800 km, the mean error stays at **0.34 knots**, against 0.39 for the ocean models on their own and 0.43 for the tide alone.
- A new source of tide plugs in **without a new tuning**: the error drops by 13%, and by 27% where the tide is strong.
- On oceans the tuning never saw, the method still does a little better than the global model.
- One of our ideas brought next to nothing: letting the tuning change from place to place. We explain why.

## The problem

Two families of data describe the current, and each sees only part of it.

**Tidal atlases** know the ebb and flood in fine detail near the coast. They know nothing of the rest: the current that runs along Norway, the eddies of the Mediterranean, the water pushed by the swell.

**Ocean models** see all of that, but on a grid of several kilometres. Near the coast their tide is often too weak. Offshore they draw realistic eddies, sometimes in the wrong place.

One could pick one or the other depending on the place. But then the current jumps at the border, and every sea needs a rule of its own. We wanted a single method, the same everywhere.

## A single sum

> current = tide + A × general current + B × wave drift

- **The tide** comes from the best source known at that place. Its weight is always 1: we never correct tidal data.
- **The general current** and **the wave drift** come from the Copernicus models. Their weights, A and B, say how much of these models is worth keeping.

When a model puts an eddy in the wrong place, counting it in full adds an error. Keeping only 60% of it loses some strength, but is closer to reality on average.

## Tuning the weights on buoys

Buoys drift on every sea and measure the current that carries them. In Europe we kept 287 of them, which follow the surface water as a boat does: 104,000 hours of measurements. The tuning looks for two maps, one for A and one for B, that meet three demands:

1. **fit the measurements** of the buoys;
2. **stay continuous**: two neighbouring points at sea have similar weights, so a place without a buoy takes the value of its neighbours;
3. **return to a mean value** far from any buoy.

![Two maps of Europe. The general current counts a little more in the Mediterranean than in the Atlantic. The wave drift counts most west of Ireland and for zero in the Mediterranean. The orange dots are the buoys.](/methodologie/tidal/coefficients-europe.en.webp)

## The trial: removing the buoys

A tuning always looks good on the data it came from. The only useful question is whether it would have been good elsewhere.

So we took the 287 buoys one by one. We removed each of them, redid the whole tuning without it, then compared the prediction with what it had really measured. It had two rivals: the tide alone, and the ocean model alone, counted in full (the regional Copernicus model in the Mediterranean, the global one elsewhere). Then we made the trial harder, by also removing every buoy that had passed within 50 km of its track, then 100, 200, 400 and 800 km.

![Mean error by buoys removed: 0.336 knots when the buoy alone is removed, 0.342 when all its neighbours within 800 km are. The ocean model alone is at 0.387 and the tide alone at 0.425.](#figure-retirees)

The error hardly moves. **At 800 km from the nearest buoy, the method keeps most of its lead**: 12% less error than the ocean model alone, against 13% with buoys close by. When the current is strong, it gets the direction wrong 5 to 6% of the time, against 7% for the ocean model and 31% for the tide alone.

## What did not work as expected

We thought most of the gain would come from the maps: weights adjusted to each place thanks to the buoys around it. **That is wrong.** Compared with a plain pair of weights for each sea, the maps gain only 0.6%. And as soon as the nearest buoy is 100 km away, they gain nothing.

To understand why, we asked each buoy for its own weights. Does the first half of its journey predict the second better than our maps, which never saw that buoy? Barely: an error of 0.318 knots against 0.321. So the right weight is not really a property of the place. It changes with the eddies and the weather.

There is another way to see this limit. Give each buoy its perfect weights, worked out afterwards on its own measurements: the error only drops to 0.31 knots. **Refining the weights cannot bring much more.** What is left comes from elsewhere: eddies in the wrong place, wind pushing the buoy, details smaller than the grid.

This disappointing result is also good news. A method that holds with two numbers for each sea does not need buoys everywhere to be used elsewhere.

## Plugging in a new tide

New tidal data come out every year. Must everything be redone each time? We tuned the weights with the tide of the global model, then replaced that tide with the one of the local atlases, **without touching the tuning**.

![Error before and after plugging in a local tide. Where the local tide is above half a knot: from 0.49 to 0.36 knots. BSH atlases: from 0.60 to 0.38. Ifremer atlases: from 0.33 to 0.28. Copernicus north-west: from 0.40 to 0.37.](#figure-branchement)

The error drops by 13% wherever an atlas answers, and by 27% where its tide is above half a knot. There, the wrong way in strong current falls from 3.6% to 0.2%. Redoing the whole tuning afterwards changes nothing we can measure.

This is the property we were after: **each new source of tide improves the result as soon as it is added**, without upsetting the rest.

## What about other oceans?

We ran the trial again with 1,402 buoys in seventeen regions of the world. This time each region is predicted with a single pair of weights, tuned on all the others.

![Difference in error with the global model in seventeen regions. The method does better everywhere, from 0.5% in Mozambique to 11% in California. The difference is not clear in Brazil, the Caribbean and Mozambique.](#figure-oceans)

The method does better than the global model in all seventeen regions, and the difference is clear in fourteen. It remains modest, 4% on average outside Europe, because we have not plugged in any local tide there yet. That is where the next gain lies.

## What this trial does not prove

- **It says nothing about tidal races.** Buoys almost never go there. In a race or a narrow, everything rests on the tidal atlas.
- **The method softens strong offshore currents.** It finds 65% of the strength of the peaks, against 91% for the ocean model alone. That is the price of a smaller mean error.
- **It is not always the best.** For 22% of the buoys, the ocean model alone does better.
- **The lead shrinks on recent buoys.** In the Atlantic and the North Sea, tuned on the buoys from before 2024 and judged on the later ones, the method keeps a 5% lead, and 4% with 2025 as the limit, a difference that is no longer clear. The tuning has not aged: adding the recent buoys changes almost nothing. The global model may have improved, we do not know yet.
- **A forecast is less accurate.** We used the archives of the models, which are better than a forecast several days ahead.
- **A buoy is not a perfect instrument.** The wind pushes it a little too.

## What comes next

The trial tells us where to look. Not for finer weights, but for **better tides** and **general currents in the right place**. In the Mediterranean, moving from the global model to a regional one cut the error by 16%, far more than all the work on the maps.

Do you produce or know of tidal or current data? An atlas, moored measurements, a coastal radar: write to us at [contact@ohmywind.fr](mailto:contact@ohmywind.fr). The method is ready for them, and we will publish what they change, for better or worse.

## Run the trial yourself

The buoys and the models are freely available from Copernicus. The Ifremer atlases must be requested from their producer: we are not allowed to redistribute them. Our calculation is open: [the script of the trial](https://github.com/qdonnars/ohmywind/blob/dev/scripts/validate_surface_current.py), [the tuning of the weights](https://github.com/qdonnars/ohmywind/blob/dev/scripts/build_weight_grid.py) and [the measurements in detail](https://github.com/qdonnars/ohmywind/blob/dev/docs/tidal-world/surface-current.md) (in French). The [Currents](/methodologie/courants) page shows the result at every point.

"Error" means the mean difference, in strength and direction, between the calculated and the measured current. A difference is called "clear" when it survives a random draw of the buoys in 95% of cases. The wrong way is counted over the quarter of the hours when the current is strongest.

**Sources.** Buoys, global model and regional models: Generated using E.U. Copernicus Marine Service Information. Tidal atlases: Ifremer (MARC, PREVIMER), SHOM and BSH.
