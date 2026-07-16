# Montreal snow routing

How many snowplows does a Montreal borough need after a snowfall, and which routes should they drive? This study compares four routing methods on the real street network of four boroughs and finds, for a given deadline, the cheapest fleet that clears every street.

Academic project at EPITA (operations research, spring 2026), in a team of five with Clémentine Frenois, Zehra Betül Dinc, Victor Allagnat and Laulita Sibelle Kenmogne Fogang. I reworked it afterwards to answer it the way a client would ask it: what to decide, what it costs, and how sure we are.

**[Open the interactive study](https://montreal-snow-routing.onrender.com)**: pick a borough, a priority rule and a deadline, and see the recommended fleet and every plow's route.

![The study for Verdun: the recommended fleet, each plow's route on the street map, and its cost, time and empty driving](docs/screenshot.png)

## The question

A borough has a fixed set of streets to clear and a deadline: by morning, say, every street must be passable. Each plow costs at least $500 for every day it is out. More plows clear the streets sooner but cost more; better routes make every plow count. The decision is a fleet size and a routing method.

## What the numbers say

All figures are for the major-roads-first rule; the page shows the other two.

| Borough | Streets | 3 plows, best routes | 3 plows, greedy routes | Cheapest fleet to clear everything in 8 h |
|---|---|---|---|---|
| Outremont | 105 km | $1,653, 4.4 h | $1,716, 6.2 h | 2 plows, $1,147 (6.2 h) |
| Verdun | 130 km | $1,704, 5.9 h | $1,791, 8.1 h | 3 plows, $1,704 (5.9 h) |
| Rivière-des-Prairies–Pointe-aux-Trembles | 264 km | $1,854, 10.5 h | $2,023, 15.7 h | 5 plows, $2,869 (6.9 h) |
| Anjou | 307 km | $1,947, 14.0 h | $2,124, 17.4 h | 6 plows, $3,460 (7.7 h) |

1. **Fleet size is the cost lever; routing is the time lever.** Each extra plow adds about $500 a day, whatever the routes. At a given fleet size, the best routes cost only about 4 to 8 % less than greedy ones, but they finish 20 to 33 % sooner, which is what lets a smaller fleet meet the deadline.
2. **Good routes waste far less road.** With the Chinese postman tours, plows drive 9 to 23 % of their distance without plowing (getting to the next street). Greedy plows drive 38 to 46 % empty.
3. **Some plows are almost free.** In Anjou, one plow needs 35 hours, so it pays a second day; two plows finish in 18 hours for $1,432 against $1,429. Doubling the fleet costs $3 and halves the wait. The cost model's day boundary matters more than the hourly rates.
4. **More plows can stop helping.** With greedy routing in Verdun, going from 3 to 4 plows makes the clear-up slower (8.1 h to 8.8 h): plows crowd the same streets. The tour-based method keeps improving, or at worst holds, up to 8 plows.

**Recommendation.** Route with the Chinese postman tours and size the fleet to the deadline: two plows for Outremont, three for Verdun, five or six for the two large boroughs if every street must be clear within 8 hours. Where the deadline allows two days, never send a single plow to a large borough.

## Method

- **Street network.** The OpenStreetMap drive network of Montreal (19,573 intersections, 48,860 street segments), cut to a rectangle around each borough. Stubs that the rectangle cuts off from the rest of the borough are left out for every method; the page says how many kilometres.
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
- The code is a Python package with tests, and the results are precomputed for a static web page.

## Limits

- The costs are the course's, not the city's: real contracts, snow depth, crew shifts and loading trucks are not modelled. The comparison between routing methods holds; the recommended fleet would move with real costs.
- Plows drive at a constant 10 km/h and both directions of a two-way street count as separate passes.
- The Chinese postman tour ignores one-way restrictions when it is built; the replay measures distance on the real network.
- The boroughs are approximated by rectangles, not their legal boundaries.

## Run it

```bash
python -m venv .venv && .venv/bin/pip install -e ".[dev]"
.venv/bin/snowroute --borough verdun --scenario p2 --plows 1-4    # compare the methods
.venv/bin/python -m snowroute.export                               # rebuild site/data
.venv/bin/python -m pytest                                         # 20 tests, a few seconds
python -m http.server --directory site                             # the page, on localhost:8000
python scripts/fetch_service_points.py                             # refresh fire, police and metro locations
```

## Layout

```
snowroute/
  graph.py            street network, priorities, borough cut-outs
  algorithms/         chinese_postman, kmeans_euler, greedy_uniform, greedy_distributed
  garages.py          plow garages and the paths to and from them
  cost.py             the cost model
  simulate.py         replays the routes and measures cost, time, empty driving, coverage
  export.py           precomputes every run for the page
  cli.py              command-line comparison
data/                 Montreal street network (GraphML) and service locations
site/                 the static page and its precomputed data
tests/                cost model and coverage tests
```

## Credits

Original project: Clémentine Frenois, Zehra Betül Dinc, Victor Allagnat, Laulita Sibelle Kenmogne Fogang and Swann Charlery-Fontes, EPITA, 2026. Street data © OpenStreetMap contributors. Fire stations and police posts: Ville de Montréal open data. Metro stations: STM.
