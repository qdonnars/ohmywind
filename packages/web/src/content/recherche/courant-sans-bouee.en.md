# Working out the current where no buoy has been

*Libramer, 24 December 2026*

A buoy measures the current where it drifts. A sailor needs it everywhere. Can a calculation be tuned on a few hundred buoys, then trusted where none has ever been? We built a trial to find out, and did our best to prove our own method wrong.

**In short**

- We removed each buoy from the tuning, with all its neighbours, before predicting what it had measured. With no other buoy left within 800 km, the mean error stays at **0.34 knots**, against 0.38 for the ocean model and 0.43 for the tide alone.
- **The lead comes from two simple things**: a better tide near the coast, and an ocean model that is toned down. Where we have no better tide, multiplying the model by a single number does as well as our method.
- A new tide plugs in **without a new tuning**: the error drops by 13%, and by 27% where the tide is strong.
- **The lead is shrinking**: 20% on the measurements of 2021, 5% on those of 2026.
- [The code and a notebook to run again](#redoing-the-trial) are online.

*This is a study, not a nautical publication. When sailing, rely on official documents and on what you observe.*

## The problem

Two families of data describe the current, and each sees only part of it.

**Tidal atlases** know the ebb and flood in fine detail near the coast. They know nothing of the rest: the current that runs along Norway, the eddies of the Mediterranean, the water pushed by the swell.

**Ocean models** see all of that, but on a grid of several kilometres. Near the coast their tide is often too weak. Offshore they draw realistic eddies, sometimes in the wrong place.

One could pick one or the other depending on the place. But then the current jumps at the border, and every sea needs a rule of its own. We wanted a single method, the same everywhere.

## A single sum

> current = tide + A × general current + B × wave drift

Adding these three parts is not our idea. Mercator Ocean already publishes that sum for the whole world: it is the global Copernicus model we use here, with a weight of 1 for each part. We change two things in it.

- **The tide** comes from the best source known at that place. Its weight stays at 1: we never correct tidal data.
- **The general current** and **the wave drift** keep their source, but are given weights, A and B, that say how much of them is worth keeping.

When a model puts an eddy in the wrong place, counting it in full adds an error. Keeping only 60% of it loses strength, but is closer to reality on average.

## Tuning the weights on buoys

Buoys drift on every sea. In Europe we kept 287 of them, or 104,000 hours of measurements, half of them more than 180 km from the coast. All have lost the drogue that held them at 15 m: they follow the surface water, as a boat does, and the wind pushes them a little. The current they measure is 0.47 knots on average.

The tuning looks for two maps, one for A and one for B, that meet three demands:

1. **fit the measurements** of the buoys;
2. **stay continuous**: two neighbouring points at sea have similar weights, so a place without a buoy takes the value of its neighbours;
3. **return to a mean value** far from any buoy.

![Two maps of Europe. The general current counts a little more in the Mediterranean than in the Atlantic. The wave drift counts most west of Ireland and for zero in the Mediterranean. The orange dots are the buoys.](/methodologie/tidal/coefficients-europe.en.webp)

In the Mediterranean, the general current comes from a regional Copernicus model, more accurate than the global one: changing model there cut the error by 16%. Next to it the buoys ask for no wave drift at all, hence the zero on the map. That model may already carry its effect; we have not checked.

## The trial: removing the buoys

A tuning always looks good on the data it came from. The only useful question is whether it would have been good elsewhere.

So we took the 287 buoys one by one. We removed each of them, redid the whole tuning without it, then compared the prediction with what it had measured. Then we made the trial harder, by also removing every buoy that had passed within 50 km of its track, then 100, 200, 400 and 800 km.

It had three rivals:

- **the tide alone**;
- **the ocean model**, as Copernicus publishes it: the regional model in the Mediterranean, the global one elsewhere;
- **that same model toned down**, that is, multiplied by a single number, also tuned on the other buoys. It is the most awkward rival: if it does as well as we do, our method is useless.

![Mean error by buoys removed: 0.336 knots when the buoy alone is removed, 0.340 when all its neighbours within 800 km are. The toned down model is at 0.354, the ocean model at 0.377 and the tide alone at 0.425.](#figure-retirees)

The error hardly moves as the buoys get further away: 11% less than the ocean model with buoys close by, 10% with none within 800 km. When the current is strong, our calculation gets the direction wrong 5% of the time, against 7% for the ocean model and 31% for the tide alone.

This is no great feat. Holding at 800 km is easy when almost any sensible pair of weights beats the model: the toned down model holds just as well. The true measure of our work is the gap with it: **5% less error**, and 4% at 800 km.

## Where the lead comes from

**From the tide.** In the Atlantic and the North Sea, where local atlases answer, we do 12% better than the ocean model, against 6.5% for the toned down model. In the Mediterranean, almost without tide, the two do exactly the same: 5%.

**From weak currents.** Below half a knot, the error drops by 19%. Above, we are level with the ocean model. Toning a model down avoids large errors when it makes up a current, but does not help when the current is really there.

**Not from the maps.** We thought most of the gain would come from weights adjusted to each place. That is wrong. Compared with a plain pair of weights for each sea, the maps gain only 0.6%, and nothing once the nearest buoy is 100 km away.

To understand why, we asked each buoy for its own weights. Does the first half of its journey predict the second better than our maps, which never saw that buoy? Barely: an error of 0.318 knots against 0.321. So the right weight is not really a property of the place. Even with perfect weights, worked out afterwards on its own measurements, the error only drops to 0.31 knots. **Refining the weights cannot bring much more.**

## Plugging in a new tide

New tidal data come out every year. Must everything be done again each time? We tuned the weights with the tide of the global model, then replaced that tide with the one of the local atlases, **without touching the tuning**.

![Error before and after plugging in a local tide. Where the local tide is above half a knot: from 0.49 to 0.36 knots. BSH, 17 buoys: from 0.60 to 0.38. Ifremer, 21 buoys: from 0.33 to 0.28. Copernicus north-west, 113 buoys: from 0.40 to 0.37.](#figure-branchement)

The error drops by 13% wherever an atlas answers, and by 27% where its tide is above half a knot. Redoing the whole tuning afterwards changes nothing measurable. This is the property we were after: **a better tide improves the result as soon as it is added**, without upsetting the rest.

Three sources were tested this way. Two of them, BSH and Copernicus, publish forecasts from which we extracted the tide ourselves: their result judges that analysis too. For the SHOM atlases, 13 buoys and 332 hours are not enough to conclude.

## What about the other oceans?

We ran the trial again with 1,402 buoys in seventeen regions of the world. This time, each region is predicted with a single pair of weights, tuned on all the others.

![Difference in error with the global model in seventeen regions. The error drops everywhere, from 0.3% off Mozambique to 11% off California. The difference is not clear off Brazil, off Mozambique and offshore.](#figure-oceans)

The error drops in all seventeen regions, by 4% on average outside Europe. But **the toned down model does exactly as well**. Without a local tide, our method brings nothing more than that restraint. This tells us where to go: there too, the gain will come from tidal atlases.

## What this trial does not prove

- **It says nothing about tidal races.** Buoys almost never go there. In a race or a narrow, everything rests on the tidal atlas.
- **The lead is shrinking over the years.** Tuned on the buoys from before 2024 and judged on the later ones, the method keeps a 5% lead in the Atlantic and the North Sea. With 2025 as the limit, 4% is left, and the difference is no longer clear. The weights move too: that of the wave drift is 0.56 on the buoys from before 2024 and 0.89 on the later ones. The global model may have improved; we do not know.
- **The method weakens offshore currents.** It finds 65% of the strength of the peaks, against 89% for the ocean model. That is the price of a lower mean error, and a sailor may prefer the other choice.
- **It is not always the best.** For 23% of the buoys, the ocean model does better.
- **A forecast is further off.** We used the archives of the models. In the application, several days ahead, the error will be larger.
- **A buoy is not a perfect instrument.** The wind pushes it the same way as the waves: the weight of the wave drift probably counts some of that effect.

## What comes next

The trial tells us where to look: not in finer weights, but in **better tides** and **general currents that are better placed**.

Do you produce or know of tide or current data? An atlas, moored measurements, a coastal radar: write to us at [contact@ohmywind.fr](mailto:contact@ohmywind.fr). The method is ready to take them in, and we will publish what they change, for better or worse.

## Redoing the trial

The heart of the calculation fits in a few lines:

```python
# One line per hour, east then
# north, in knots.
parts = np.column_stack(
    [general, waves])

# A buoy counts as the square
# root of its hours.
p = hours_of_the_buoy ** -0.25
A, B = np.linalg.lstsq(
    p[:, None] * parts,
    p * (measured - tide),
)[0]

current = (tide + A * general
           + B * waves)
```

**[Open the notebook](https://github.com/qdonnars/ohmywind/blob/dev/docs/recherche/courant-sans-bouee.en.ipynb)**

The notebook goes through the tuning, the removed buoys, the toned down model, the plugging in of a tide and the other oceans, with the code and the results side by side. It runs again in under a minute on an ordinary computer, and one section awaits your own source of tide.

Nothing to install: you can also [run it online](https://colab.research.google.com/github/qdonnars/ohmywind/blob/dev/docs/recherche/courant-sans-bouee.en.ipynb), with a Google account.

It reads [the set of buoys](https://huggingface.co/datasets/Qdonnars/ohmywind-buoys), free to download: 1,402 surface buoys, with the three parts of the model at each hour. The Ifremer atlases are not in it, as we may not hand them on, nor are those of SHOM. Its figures are therefore close to those of this article, not identical.

To redo everything from the original data:

- [build the set of buoys](https://github.com/qdonnars/ohmywind/blob/dev/scripts/build_buoy_benchmark.py), with a free Copernicus account;
- [tune the maps of weights](https://github.com/qdonnars/ohmywind/blob/dev/scripts/build_weight_grid.py);
- [run the full trial](https://github.com/qdonnars/ohmywind/blob/dev/scripts/validate_surface_current.py), which writes every figure of this article;
- [read the detail of the measurements](https://github.com/qdonnars/ohmywind/blob/dev/docs/tidal-world/surface-current.md) (in French).

The page [Currents](/methodologie/courants) shows the result at every point.

**The words used.** "Error": the mean length of the gap between the computed arrow and the measured one. "Clear": which withstands a random draw of the buoys, in 95% of cases. "Wrong direction": more than 90° apart, counted on the quarter of the hours when the current is strongest.

**Sources.** Drifting buoys ([10.48670/moi-00041](https://doi.org/10.48670/moi-00041)), global model ([10.48670/moi-00016](https://doi.org/10.48670/moi-00016)), regional models of the Mediterranean ([10.48670/mds-00359](https://doi.org/10.48670/mds-00359)) and of the north-west shelf ([10.48670/moi-00054](https://doi.org/10.48670/moi-00054)): Generated using E.U. Copernicus Marine Service Information. Tidal atlases: Ifremer (MARC, PREVIMER); SHOM, Licence Ouverte 2.0; BSH, CC BY 4.0, analysed and modified by us. None of these bodies has reviewed this work.
