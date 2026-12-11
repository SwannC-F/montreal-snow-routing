# Montreal snow routing

How many snowplows does Montreal need after a snowfall, and which routes should they drive? This study compares four routing methods on the real street network of all 19 boroughs, finds for a given deadline the cheapest fleet that clears every street of each borough, and adds them up for the whole city.

Academic project at EPITA (operations research, spring 2026), in a team of five with Clémentine Frenois, Zehra Betül Dinc, Victor Allagnat and Laulita Sibelle Kenmogne Fogang. I reworked it afterwards to answer it the way a client would ask it: what to decide, what it costs, and how sure we are.

**[Open the interactive study](https://montreal-snow-routing.onrender.com)**: start from the whole city, pick a deadline and a priority rule, see what each borough needs, then open a borough to replay the night plow by plow. Change the cost model and every recommendation moves.

![The whole city at an 8-hour deadline: 120 plows for $69,270, each borough shaded by whether it clears in time and labelled with the plows it needs](docs/city.png)

![The study for Anjou: the cheapest fleet that clears every street within 8 hours, and each of its five plows' routes on the street map](docs/screenshot.png)

## The question

A borough has a fixed set of streets to clear and a deadline: by morning, say, every street must be passable. Each plow costs at least $500 for every day it is out. More plows clear the streets sooner but cost more; better routes make every plow count. The decision is a fleet size and a routing method.

## What the numbers say

All figures are for the major-roads-first rule and the course's cost model; the page shows the other two rules and lets you change the costs.

**The whole city.** Each borough gets the cheapest fleet that clears all its streets by the deadline; where none of up to 12 plows can, its fastest fleet is counted.

| Every street clear within | Plows | Cost per snowfall | Boroughs that make it |
|---|---|---|---|
| 24 hours | 42 | $29,713 | 19 of 19 |
| 12 hours | 83 | $50,455 | 19 of 19 |
| 8 hours | 120 | $69,270 | 17 of 19 |
| 6 hours | 158 | $88,541 | 16 of 19 |
| 4 hours | 199 | $109,317 | 7 of 19 |

**Borough by borough.**

| Borough | Streets | 3 plows, best routes | 3 plows, greedy routes | Cheapest fleet to clear everything in 8 h |
|---|---|---|---|---|
| Outremont | 67 km | $1,599, 3.0 h | $1,647, 4.1 h | 1 plow, $592 (7.6 h) |
| Le Plateau-Mont-Royal | 163 km | $1,743, 7.0 h | $1,827, 10.2 h | 3 plows, $1,743 (7.0 h) |
| Verdun | 162 km | $1,746, 7.1 h | $1,827, 9.0 h | 3 plows, $1,746 (7.1 h) |
| Anjou | 231 km | $1,848, 10.7 h | $1,997, 14.6 h | 5 plows, $2,857 (7.5 h) |
| Ville-Marie | 267 km | $1,940, 13.2 h | $2,163, 20.0 h | 6 plows, $3,459 (7.3 h) |
| Ahuntsic-Cartierville | 482 km | $2,186, 19.4 h | $4,019, 29.6 h | 10 plows, $5,735 (6.7 h) |
| Saint-Laurent | 588 km | $2,887, 32.0 h | $4,329, 39.9 h | none of up to 12 plows |
| Rivière-des-Prairies–Pointe-aux-Trembles | 716 km | $3,449, 28.8 h | $4,295, 38.8 h | none of up to 12 plows |

The page has the other eleven boroughs.

1. **The deadline is the city's biggest cost decision.** Clearing every street in 12 hours instead of 24 costs $20,742 more per snowfall; 8 hours instead of 12, another $18,815. On greedy routes the same 8-hour target takes 173 plows and $105,245, 52 % more than the best routes, and only 9 boroughs make it.
2. **Fleet size is the cost lever; routing is the time lever.** Each extra plow adds about $500 a day, whatever the routes. At a given fleet size, the Chinese postman routes cost a median 8 % less than greedy ones, but finish a median 35 % sooner (13 to 61 % across boroughs and fleet sizes), which is what lets a smaller fleet meet the deadline.
3. **Good routes waste far less road.** With the Chinese postman tours, plows drive a median 19 % of their distance without plowing (getting to the next street); greedy plows drive a median 50 % empty.
4. **A second plow is almost free in most boroughs.** Wherever one plow needs more than a day, it pays a second day anyway: in Anjou one plow takes 28 hours for $1,339, two take 15.5 hours for $1,348. In twelve of the nineteen boroughs, the second plow costs under $12 and halves the wait. The cost model's day boundary matters more than its hourly rates.
5. **Two boroughs are too big for one depot.** Saint-Laurent and Rivière-des-Prairies–Pointe-aux-Trembles are not cleared within 8 hours by any fleet of up to 12 plows: twelve plows on the best routes still take 11.9 and 9.8 hours. They need splitting into sectors with depots of their own, which this study does not model.
6. **More plows can stop helping.** With greedy routing, adding a plow makes the clear-up slower somewhere in 18 of the 19 boroughs: plows crowd the same streets. The tour-based method also stalls in seven boroughs, from eight plows up.

**Recommendation.** Route with the Chinese postman tours and size the fleet to the deadline: about 120 plows for the whole city at 8 hours, 83 at 12, from one plow in Outremont to ten in Ahuntsic-Cartierville for an 8-hour target. Where the deadline allows more than a day, never send a single plow to a large borough: the second one costs almost nothing. Split Saint-Laurent and Rivière-des-Prairies–Pointe-aux-Trembles into sectors before sizing their fleets.

## Method

- **Street network.** The OpenStreetMap drive network of Montreal (19,573 intersections, 48,860 street segments), cut along the legal boundary of each of the 19 boroughs (Montreal open data): a street belongs to a borough when both its ends do. A part of a borough that reaches the rest only through streets outside it, such as Île-des-Sœurs in Verdun, is joined to it by the shortest such path (1.5 km of bridge for Verdun), which the plows drive too; stubs shorter than 500 m that a boundary cuts off are left out for every method. The page says how many kilometres either way.
- **Priorities.** Each street gets a rank from its road class (motorways and arterials first, residential streets last). Three rules change what comes first:
  - *Emergency services first* also ranks first every street within 150 m of a fire station or a neighbourhood police post (Montreal open data, 95 sites).
  - *Major roads first* uses the road class alone.
  - *Public transit first* ranks first the streets within 150 m of a metro station (STM data, 68 stations).
- **Four routing methods.**
  - *Chinese postman*: make the network Eulerian by duplicating the shortest set of streets, build one closed tour that drives every street, cut it into equal stretches, one per plow.
  - *Districts*: split the borough into one geographic cluster per plow with k-means, then tour each district on its own.
  - *Greedy*: at every corner, each plow takes the most urgent unplowed street within reach.
  - *Greedy by tier*: plows are split between priority tiers and go greedy within their tier.
- **Costs.** The course's cost model: $1.10 per km, $500 per day per plow, $1.10 per hour for the first 8 hours of a day and $1.30 after, plows at 10 km/h. Plows start from the depots in or near the borough, out of 19 spread across the island as in the course version (the borough's centre if none is close), and end at the nearest one.
- **Measured, not claimed.** Every route is replayed segment by segment. The figures are what the plows actually drove: total distance, the share driven without plowing, the share of streets cleared, and when the last street of each priority level was cleared.

## What changed from the course version

- The district method dropped every street that crosses from one district to the next: with three plows, 8 % of Outremont was never plowed, which made it look cheaper than it was. Each street now belongs to the district it starts in, and every method is checked to clear 100 % of the streets.
- The emergency and transit rules read a data file that was missing from the repository, so they behaved like the road-class rule. The fire stations, police posts and metro stations now come from Montreal's and the STM's open data, with a script to refresh them.
- The boroughs were rectangles around four of them; they are now the 19 legal boundaries, which changes every figure (Outremont's rectangle took in 38 km of its neighbours' streets).
- The code is a Python package with tests. Every run is precomputed for a static web page, which recomputes costs in the browser from each plow's replayed kilometres, adds the 19 boroughs up for the whole city, and replays the routes over time.

## Limits

- The costs are the course's, not the city's: real contracts, snow depth, crew shifts and loading trucks are not modelled. The comparison between routing methods holds; the recommended fleet would move with real costs.
- Plows drive at a constant 10 km/h and both directions of a two-way street count as separate passes.
- The Chinese postman tour ignores one-way restrictions when it is built; the replay measures distance on the real network.
- Each borough is cleared from its own depots as a whole; splitting the largest ones into sectors is not modelled.
- The OpenStreetMap network stores each street segment as a straight line between intersections, so curves are drawn as chords on the map; the lengths are the real ones.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/snowroute --borough verdun --scenario p2 --plows 1-4    # compare the methods
.venv/bin/python scripts/build_network.py                          # rebuild the compact network and the borough outlines
.venv/bin/python -m snowroute.export                               # rebuild site/data, about 15 minutes
.venv/bin/python -m pytest                                         # 25 tests, a few seconds
python -m http.server --directory site                             # the page, on localhost:8000
python scripts/fetch_service_points.py                             # refresh fire, police and metro locations
```

## Layout

```
snowroute/
  graph.py            street network, priorities, borough cut-outs along the legal boundaries
  algorithms/         chinese_postman, kmeans_euler, greedy_uniform, greedy_distributed
  garages.py          plow garages and the paths to and from them
  cost.py             the cost model
  simulate.py         replays the routes and measures cost, time, empty driving, coverage
  export.py           precomputes every run for the page (gzipped JSON) and the whole-city summaries
  cli.py              command-line comparison
data/                 Montreal street network (GraphML source and compact copy), borough outlines, service locations
scripts/              rebuild the compact network and the service locations from open data
site/                 the static page and its precomputed data (design rules in DESIGN.md)
tests/                cost model and coverage tests
```

## Credits

Original project: Clémentine Frenois, Zehra Betül Dinc, Victor Allagnat, Laulita Sibelle Kenmogne Fogang and Swann Charlery-Fontes, EPITA, 2026. Street data © OpenStreetMap contributors. Borough boundaries, fire stations and police posts: Ville de Montréal open data (CC BY 4.0). Metro stations: STM.
