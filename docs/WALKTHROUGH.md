# Loom walkthrough (about 7 minutes)

Before recording: check the live site works, plan one trip so forecasts are cached, and pick a trip with real weather on it.

**0:00 – The problem.** "A driver needs the safest route for the time they'll actually be on each stretch of road, not the weather right now."

**0:30 – Plan a trip.** Fill in the form. Point out that departure is in the origin's time zone.

**1:15 – The recommendation.** Read the reason aloud. Compare the three cards: time, miles and miles at each risk level.

**2:00 – Checkpoints.** Open one. Show the ETA, the weather at that ETA, and why it got its level. Switch to 10 miles, then 50.

**2:45 – The load rule.** Edit the trip and change the load across 30,000 or 40,000 lb. This only changes the result where wind is 35 mph or more, so say that if today is calm.

**3:30 – The heatmap.** Press play. Follow the truck and the weather together. Switch between Risk, Wind, Rain and Snow.

**4:15 – The code.** Open `backend/trips/domain/risk.py` and `ranking.py`: plain Python, tested at every threshold. Then `services/analyse_trip.py`, which ties routes, ETAs and weather together.

**5:30 – Three decisions worth explaining.**
1. The brief's ranking doesn't mention No Travel, so read literally a closed route could win. Those routes always rank last here.
2. The brief asks for a balance between risk and time. Severe and High miles always decide first, but routes with nearly the same average risk are settled by time. Followed to the letter, Los Angeles to Las Vegas took 3 h 48 min longer to avoid 25 Moderate miles.
3. The slider repaints a canvas and never calls the server, which keeps it smooth.

**6:30 – Limits and next steps.** No rest breaks in ETAs yet, US only, one server instance. Next: hours-of-service breaks and "leave later" suggestions.
