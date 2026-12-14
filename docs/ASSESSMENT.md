# Assessment brief

The task, copied from the assessment PDF (`fs-assessment-spotter.pdf`, Spotter, Full Stack Developer). **This file is the source of truth for scope.** If another doc disagrees with it, this file wins. Read it before planning a phase.

## Goal

Build a **React + Django** web app that helps a truck driver choose the safest route based on **weather, load weight and travel time**.

## The user enters

- Origin and destination
- Departure date and time
- Load weight

## The app must

1. Generate **3 route options** using a routing API.
2. Sample weather every **10 / 25 / 50 miles**, using the truck's **estimated arrival time** at each checkpoint.
3. Calculate weather risk using the risk and load rules below.
4. Recommend the best route, balancing **weather risk and travel time**.
5. Show all routes, checkpoints, risk levels, ETAs and route summaries **on a map**.
6. Show a **weather heatmap along the trip corridor** with a **0–48 hour forecast slider**.

Third-party APIs may be used for routing, geocoding and weather. No routing engine needs to be built.

## Risk rules

| Condition | Low | Moderate | High | Severe | No Travel |
| --- | --- | --- | --- | --- | --- |
| Wind | < 25 mph | 25–34 | 35–44 | 45–54 | ≥ 55 mph |
| Rain | < 0.10 in/hr | 0.10–0.25 | 0.25–0.50 | 0.50–1.00 | > 1.00 |
| Snow | < 0.5 in/hr | 0.5–1.0 | 1.0–2.0 | 2.0–3.0 | > 3.0 |

## Load rules

- ≥ 55 mph: **No Travel** for any load
- 45–54 mph and > 30,000 lb: **No Travel**
- 35–44 mph and > 40,000 lb: **Severe**

## Route recommendation

Prefer, in this order:

1. Fewest Severe miles
2. Fewest High miles
3. Lowest average risk
4. Shortest travel time

## Deliverables

- GitHub repository
- Hosted application
- 5–10 minute Loom walkthrough

## Evaluation

| Weight | Area |
| --- | --- |
| 40% | Routes, weather, risk and recommendation logic |
| 40% | UI, map and heatmap smoothness and performance |
| 15% | Code quality |
| 5% | Documentation and walkthrough |

> "Prioritize correctness and clarity over extra features."

## What this means for our decisions

- Performance is 40% of the grade, with the UI: keep the bundle small, add only packages that earn their place, and update the map without React re-renders.
- Correctness before features: anything the brief does not ask for (login, saved trips, a health endpoint) is left out unless the owner decides otherwise. The owner decided for a health endpoint in Phase 7: it wakes the sleeping free server when the page opens.

## Where each requirement is built

| Requirement | Where | Status |
| --- | --- | --- |
| Origin, destination, departure, load inputs | Step 4b (trip form); API in Step 3c | Done |
| 3 route options | Step 3b (HERE alternatives plus detours) | Done |
| Weather every 10 / 25 / 50 miles at the ETA | Steps 2b and 3a | Done |
| Risk and load rules | Phase 1 | Done |
| Recommendation | Phase 1 (ranker), Step 3b | Done |
| Routes, checkpoints, risk, ETAs, summaries on a map | Step 4c (map), Step 4d (summaries) | Done |
| Heatmap with 0–48 hour slider | Phase 5 (Steps 5a to 5d) | Done |
| Hosted application | Phase 7 (API on Render, web app on Firebase Hosting; both free plans) | Live since Step 7b: https://truck-driver-1f209.web.app. Step 7c (checks) and 7d (README) next |
| Loom walkthrough | The owner | Planned |
| Login | Not asked for | Not built (owner's decision, Phase 5) |
