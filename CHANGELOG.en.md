# What's new in OhMyWind

Every OhMyWind release, newest first. The ohmywind.fr site and the MCP server share one version number; the Android app keeps its own on the Play Store.

This is a translation of [CHANGELOG.md](CHANGELOG.md), the French text being the reference. Each release is also published on the repository's [Releases](https://github.com/qdonnars/ohmywind/releases) page, and the app shows this log on its "What's new" page.

## 1.17.0 · Next release · Truer currents, and the height of water in harbour

### New

- The current is now complete everywhere in Europe: the ocean's general current and the drift due to the waves are added to the tide, as along Norway, off Ireland or in the Mediterranean. The share of each changes from place to place and is set on the measurements of 287 drifting buoys. In the Mediterranean, the general current comes from a regional model that is more accurate than the global one: three times fewer wrong directions on the buoys. In enclosed water such as the Rade de Brest, only the tide counts; in a strait that only the global model covers, such as the Øresund, its current is kept whole (#734, #735, #736, #741).
- On the "Currents" page, the card of a point gives the current of the next 48 hours, with its direction. "Show the components" breaks it down hour by hour: the tide, the general current and the waves, each with its source and its weight there. The page explains how these weights were set, with maps. In a pass where our source gives too weak a current, such as the Pentland Firth, the card carries the same warning as the spot (#734, #738, #740).
- Libramer, the association behind OhMyWind, opens a "Research" page. The first article tells how we tested our current calculation: by removing buoys, then checking that it would have been right without them, limits included. The code and the buoys are open, with a notebook you can run again (#739, #742, #743).
- The "Currents" page is new: a map where the colour gives the speed of the complete current at its strongest, a confidence badge on each assessed pass, and a card for every point you tap at sea, with its source and how far to trust the speed and the timing. The global model is in colour too, and each source shows on a small map where it answers (#720, #721, #737).
- Under a spot's currents, one line says where the value comes from and how far to trust it. The confidence is the lower of the two, speed or timing; the card of the point gives both. What we have not assessed is not rated (#720, #726).
- Our current sources are chosen on measurements: each one is compared with radars and instruments at sea, in 27 places, and the scores are published. The page also says where each value comes from, directly available or computed (#709, #715).
- Your plan gives the height of water at the departure and at the arrival, and says whether it is rising or falling. It is still missing in some harbours outside France, such as Dublin or Cuxhaven (#687).
- In the boat settings, "Avoid the night" adds a departure or an arrival at night to the alerts, with the time of sunrise or sunset. The setting is off to begin with and does not change the calculation (#687).
- When the forecast gives gusts, the wind alert states them next to the mean wind, and a separate alert warns you from 34 knots. The difficulty of the passage does not change (#685).
- A link to a trip can open a comparison of departures or routes directly. Its address keeps it: reload it, save it or send it, and the same one opens (#684).
- In Claude and ChatGPT, the trip card has a new layout: pick the route and the departure at the top, read the result below, and one button opens the same comparison in OhMyWind (#686, #698).
- Before computing a trip, OhMyWind gives your assistant the tide at both harbours, sunrise and sunset, and what is worth checking or asking you: harbour access, your draught, night sailing (#692).
- For each departure your assistant sees what matters at that hour: water missing at the harbour, the wait at a gate, the strongest current met, a night at sea. If you rule out the night, the card opens on a daylight departure (#697, #704).
- Every water height your assistant gives comes with a reminder: it is computed and can be wrong inside a harbour, so check the port's tide table (#704).
- On the site for assistants (mcp.ohmywind.fr), a "How it works" page shows who does what between you, your assistant and OhMyWind, with instructions ready to copy (#700).
- The press page adds Peter Gustafsson's article on BLUR.SE, which names OhMyWind among the sailing software built with artificial intelligence (#702).
- Your plan stays on screen once you are at sea, even offline: the app says the departure time has passed (#749).
- A forecast left open updates by itself, "Now" follows the clock and the forecast date is always visible (#749).
- A route that outlasts the wind forecast is now flagged, with the miles concerned (#750).
- On first opening, a card says what the app does and offers to plan a passage or check the weather at a place (#751).
- The "Plan" button is always visible on the map (#751).
- Country, sea and town names appear in your language (#751).
- From the keyboard, you can open your spots, step through the hours and remove a waypoint (#751).
- A shared link shows a picture and a description of the app (#751).
- Under each plan, a reminder: the app helps you decide, the official forecast and your charts are still to be read before you leave (#753).
- When the weather service does not answer, your plan uses the last forecast received and tells you its time (#752).

### Fixes

- "Now" gives the current of this very minute, no longer that of the hour under way: near the turn of the tide, the direction shown could be the opposite of the real one (#744).
- A trip that the current makes impossible to hold no longer looks like an ordinary one: the warning shows at once, the leg is marked and the arrival time carries a "≈" (#744).
- On a leg, across, with or against you is read from the direction of the current, even where it is stronger than the boat. The warning of wind against current now says that its figure is the strongest met (#744).
- In Zeeland, the currents of the Scheldt now come from Copernicus: the atlas used so far saw half of them at Vlissingen and gave them the wrong way round at Hansweert. At Bath, where no source sees the current, the app says "unknown". The Grevelingen, the Veerse Meer and the Haringvliet, closed by dams, no longer announce a tide (#744).
- Fifteen passes were read beside their current, such as Port-Navalo, the Teignouse or the Alderney Race. Their point is now where it is strongest (#744).
- The map of currents says that it shows the strongest values from 1 to 15 March 2026, and what a straight edge means. The tables give the time zone of their hours, and speeds are in "kn" or knots everywhere (#744).
- Opening the app while the site was being updated could leave a blank page, at every visit. It now repairs itself within seconds, and a missing file is no longer kept (#724, #732).
- Around Saint-Malo and Cap Fréhel, the current shown sometimes pointed the wrong way at neaps. The time of high water it is computed from is corrected (#712).
- Passage times change. The wind, the sea and the current are those of the hour you are there, and the current is followed hour by hour: if it turns on the way, the duration takes it into account (#691, #695).
- The current is read all along the route, every half mile, and no longer only at the middle of each leg. Leaving the Gulf of Morbihan, the calculation sees 6 knots where it saw 2.4. The detail of a leg gives the strongest current met (#696).
- A current across the route makes it longer: the boat corrects its heading to stay on the drawn line. If it is stronger than the boat, a warning says so (#693).
- Currents are closer to reality east of the Strait of Gibraltar, off north Cornwall, off Portugal and Spain, and off western Norway: the global model replaces tidal atlases that announced too little there and often pointed the wrong way (#709, #715).
- In the Bristol Channel, currents and water heights are far less underestimated (#681).
- A spot's page and the plan map now show the detailed currents of the North Sea and the Elbe estuary. The app was keeping those of the global model, or saying "current unknown", as off Cuxhaven (#679).
- In the Elbe estuary and the German Bight, the time the stream turns is more accurate: the currents come from two months of German forecasts instead of five days (#694).
- In a pass where our source gives too weak a current, as at Cap Ferret or Chausey, the value stays on screen with a warning and the strongest current stated by nautical publications. Twenty-three more passes are followed (#690, #701, #711, #715, #720).
- Where our source sees less than a quarter of the published current, or points the wrong way, the app no longer shows a figure: a hatched band says "Unknown", with the published current. This is the case at the Étel bar, in the Adour, and at the entrances to Saint-Malo and Lorient. The height of water stays (#701, #720).
- The app no longer says "currents probably wrong" where we have compared nothing, as off Norfolk. It trusts the source, and warns only where a comparison shows too weak a current (#722).
- Confidence in a current only drops when an official reference says otherwise, or when two serious sources contradict each other. A figure found on a sailing website is no longer enough: the warning goes away in the Auray river, at La Teignouse and at Bréhat. Off the French coast, about one point in two now has a rating (#727).
- In the Strait of Gibraltar and in passes such as the Pentland Firth, Ramsey Sound or the Strait of Messina, the app now gives a current instead of "unknown" (#701, #711).
- Above the Arzal dam, on the Vilaine, the app no longer announces a tide or a tidal current: the dam stops them (#720).
- The resolution of each source of currents is shown, in the list of sources, on the card of a point and under the currents of a spot: 250 m, 1.5 km and 8 km do not see the same passes (#726).
- Zooming in on the current map outlines the cells of each source. The difference between 250 m and 8 km shows at a glance (#728).
- On the currents map, the colour along the coasts is that of the current the app uses. South of the Goulet de Brest and in the coves of the roadstead, large squares from a coarser source took its place (#730).
- On the current map, the water stays without a colour where the current is unknown, and in lakes (#731, #733).
- On a phone, in the list of other departures, wind and sea no longer run together: "15–22" and "1.3–1.6" read as one number (#729).
- Waves, and the current when it comes from the global model, are read at the place nearest to your point. Three times out of four they were taken further south or west, up to about ten kilometres away (#714).
- The height of water at the back of harbours is right: it no longer changes by several metres when the point is placed a few hundred metres further, as in Saint-Malo or Les Sables-d'Olonne. In Vannes and Ars-en-Ré it now comes from the tidal atlas (#680, #688).
- Chart datum follows the levels published by the Shom: in most French harbours the height given was too low, by up to 40 cm in La Rochelle. Where it is not reliable, as in Rochefort, it is no longer shown (#680).
- The tidal coefficient follows the official definition, much closer to the published tables (#681, #712).
- The plan map no longer shows a depth under your waypoints: the grid was too coarse, a rock could lie awash where 10 m were announced. For depths, rely on your nautical chart (#703).
- The direction of the stream is told from your boat. Your assistant now gets "with you" or "against you", and for a pass the hours at which it runs each way: it sometimes announced it the wrong way round (#716, #717).
- When your assistant reads the current beside a pass, OhMyWind points out the place close by where it runs much harder, or the neighbouring pass whose current is unknown (#719, #720).
- Your assistant can no longer compute a trip that runs across an island or a peninsula, such as Groix, Porquerolles or Quiberon. OhMyWind refuses the route and most often offers one at sea, to check on the map (#710).
- The "Wind against current" alert now says that the current runs against the wind. In German, Spanish and Italian it spoke of a foul current, even when it was carrying the boat (#716).
- Every current source is credited, and SHOM currents are described as what they are, computed values. When our tidal atlases do not answer, the app says so instead of changing source without a word (#689).
- Comparing departures for a route you have just changed no longer shows the old passage when you go back to the plan. In the installed app, a link to a trip opens even when a plan is already on screen (#684).
- If a calculation fails, the plan on screen stays, with a button to try again (#749).
- Wind appears without waiting for waves and tides. With no answer, the app shows the last saved forecast, with its date (#749).
- A weather service outage is reported as such, no longer as missing data (#749).
- Outside Paris time, the day shown matches the hours, and a shared plan keeps its departure time across time zones (#749).
- AI assistants: where the stream in a pass is unknown or underestimated (Corryvreckan, the Swellies, Falls of Lora…), every answer now says so the same way, with the published stream (#750).
- AI assistants: comparing departures now says how many were left out because the forecast does not reach them (#750).
- AI assistants: a period that is too long or beyond the forecast is declined with a clear explanation (#750).
- In dark mode, secondary text, buttons and tables are easier to read (#751).
- When the general current and the wave drift are missing, the current sheet and the plan say that only the tide is counted (#752).
- The server stays responsive when several people compare departures at the same time (#752).

### Behind the scenes

- Comparing a week of departures is about five times faster, and the server uses far less memory (#673, #713).
- For programs connected to our server for assistants: `favourable` and `adverse` become `stream_with_you` and `stream_against_you` in `get_tidal_stream` (#716).
- The server installs exactly the versions the tests checked, one deployment at a time (#746).
- The server and the site are checked automatically every half hour (#746).
- Current directions are checked against the real atlases whenever the calculation changes (#746).
- A page explains how to report a security flaw privately (#746).
- The privacy policy describes what an AI assistant sends us, and the server log can no longer be traced back to an address (#753).

## 1.16.3 · 2026-12-22 · The association's page

### New

- A page introduces Libramer, the association that publishes OhMyWind: its mission, how it works, its legal details and how to take part. You reach it from "About" (#671).

### Fixes

- The association's page says "no account and no subscription", and the terms of use in German describe Libramer's status more accurately (#675).

### Behind the scenes

- The QR code on our flyers will open the app directly on an iPhone where it is installed, from its next version (#657).
- The automated test on the iPhone simulator is green again (#659).

## 1.16.2 · 2026-12-02 · One link to the app

### New

- ohmywind.fr/app takes you to the right place: the App Store on an iPhone, Google Play on Android, the site on a computer (#650).
- The QR code on our flyers goes through go.ohmywind.fr, which does the same and takes you to the right place even if you have already opened the site on that phone (#655).

### Behind the scenes

- The App Store and Google Play listings are reworked: nine visuals, the drawn route first, tidal streams, route comparison and a shorter description (#652).
- The apps move to 2.0.2, to carry the new App Store listing (#651).
- A new flyer for sailing schools: four screens of the app, a Brest → Camaret example and a single QR code (#653).

## 1.16.1 · 2026-12-01 · The plan rethought on a phone, and a short card in your assistant

### New

- On a phone, "Compare" and "New route" sit on the map, and the departure line comes down to the time and "Edit" (#629).
- On a phone, opening a leg raises the panel to its detail and frames the map on it; its steps are browsed by swiping from one card to the next (#630, #635, #639).
- On a phone, comparing other departures or another route no longer changes your plan: you tap an option to see it, then "Keep" to adopt it, and "Undo" goes back (#631, #638).
- On a phone, as soon as you change the route, the panel folds down to "The route has changed" and its "Recalculate" button, to leave the map to the route (#636).
- Opened in the browser of an iPhone or an iPad, the site offers to install the app from the App Store (#644).
- In your assistant, the plan fits in a short card: the choice of departure or route, the summary, the most serious alert and the map. "Détail et carte" opens it full screen, with every leg (#633, #634).

### Fixes

- In the Android app, the buttons at the bottom of the screen no longer go under the phone's own buttons (#640, #641).
- On a phone, the route is framed above the buttons of the map (#637).
- Under the legs of the plan, the "Forecast from …" line carries only its date; the Open-Meteo credit and its licence stay in the menu (#646).
- In your assistant, the plan view says when the computation failed instead of loading forever, and a six-hour duration no longer shows as "5h60" (#632).

### Behind the scenes

- The iPhone and iPad apps are built with the iOS 27 tools (#626, #628).
- The flyer for sailing schools carries the link to the App Store, where the app is available, and a line for sponsors (#642, #647).
- The store listing visuals exist in five languages (#645).
- The apps move to 2.0.1, to carry new screenshots and a new description on the App Store (#648).

## 1.16.0 · 2026-11-25 · A full-screen map, new Settings, and routes redrawn at sea by the app

### New

- The map takes the whole screen: no more bar at the top, the menu, the search and the settings float on the map, in the explorer, the planner and the comparison of spots (#599, #600, #619).
- In the comparison of spots, no more column on the right on a computer: your spots are picked everywhere with the "Spots" button (#619).
- On a computer, the planner panel sits on the map, detached from the edges; the buttons and the search line up beside it (#603).
- The menu opens on the side and gathers everything: Explore, Plan, Compare, What's new, Settings, Methodology and About (#595).
- The Settings open over the map, without leaving the page, with the same screens on phone, tablet and computer (#596, #597, #598).
- The theme can follow your device's, with the Auto mode (#594).
- Seamarks are set once for both maps, in the Settings, and are shown by default (#594, #610).
- On a phone, the search opens full screen and offers your spots first (#599).
- A route drawn across an island or a peninsula is redrawn at sea before the computation, from Lisbon to Rotterdam and from Alicante to Naples; "Back to my route" undoes it (#573, #586, #593).
- With a mouse, + and − buttons zoom the maps (#470, #587).
- When a weather model does not cover the chosen place, the table says which one replaces it (#597).

### Fixes

- The figures of a plan add up: speeds, distances and durations agree (#532, #583).
- On a phone, the keyboard no longer hides what you are typing (#569, #584, #608, #609, #612, #614).
- Without a network, a discreet message tells you when a request fails, and the computation resumes once the network is back, without reloading the page (#607, #611).
- In a phone's browser, or from the home screen, the bottom of the screen is no longer cut off (#613).
- A saved spot is no longer framed by a square when you touch it (#545, #584).
- In the comparison of spots, a point placed on land no longer shows waves (#480, #582).
- In the planner on a phone, the map buttons no longer overlap and the map stays visible when the drawer is pulled up (#579, #587).
- The map hints say tap on a touch screen and click with a mouse (#579, #587).
- The settings tell the truth on two points: your preferences stay on the device, and the order of the weather models also counts for your passage plans (#579, #587, #600).
- "Keep the screen on" is no longer offered on a computer, where it is of no use (#602).
- On iPhone, from iOS 27, the position is asked for only once; this fix comes with the next version of the app (#571, #585).

### Behind the scenes

- Routes are drawn on your device: the server now only provides the coastline (#586, #590).
- The automated tests of the apps are more reliable (#578, #604).

## 1.15.0 · 2026-11-24 · Offline at sea, and real mobile apps

### New

- Without a network, the app reopens on what you were looking at: the forecasts of the last place you opened and of your saved spots stay on the device and show with their date, and an installed app comes back to the plan in progress (#537, #561).
- Every page opens offline once the app is installed, methodology and settings included (#561).
- In the assistant, a plan gives the tide at departure and at arrival, and can be computed with your boat's polar (#542).
- The link to a plan given by the assistant carries the engine and the efficiency of the computation, and the app applies them to that plan without touching your settings (#534, #541, #543).
- The mobile apps gain what a site cannot do: a vibration when a route point is dropped, a screen that stays on while a plan is shown (a setting turns it off), shortcuts on the icon, links to the site that open the app, and a copy of your spots and settings kept by the phone (#557, #563).
- Opened on a phone, the site offers to install the app (#560).
- The methodology, privacy and terms pages follow the app's light or dark theme (#557).

### Fixes

- On a phone, the plan drawer gives way instead of pushing the page off the screen (#563).
- In the explorer, the tabs fade out against the locate button instead of being cut off (#558).
- When the network comes back, the explorer no longer stays empty for half an hour (#561).
- On a wide touch screen, the map hint speaks of a long press and no longer of a right click (#563).
- The plan page no longer slides up under the status bar on a small screen or in landscape: only the drawer's content scrolls.
- In the app, going back from a plan reopened at launch returns to the map instead of closing the app.
- The app notices when the phone loses its network: the offline banner shows, and the spot comparison says so.

### Behind the scenes

- The privacy policy says exactly what leaves your device and what the server and its relay log (#562, #564).
- The mobile apps are tested on an emulator and a simulator before each release: first launch, relaunch, server down, plan page (#557, #563).
- A server deployment waits for the new version to answer before calling itself done (#553).

## 1.14.0 · 2026-11-21 · A page to plug OhMyWind into your assistant

### New

- The mcp.ohmywind.fr page now speaks to sailors: three sailing questions played out on the map, one button per assistant (Claude, ChatGPT, Vibe), examples to copy and a FAQ; the technical part folds into "For developers" (#549, #551, #552).
- The page comes in five languages, picked from your browser, with a selector at the top (#544).

### Behind the scenes

- The press release cites the Multicoques Mag article, and the flyer for sailing schools is up to date, with QR codes for ChatGPT, Claude and the other assistants (#550, #554).

## 1.13.0 · 2026-11-11 · Harmonised tables, a faster and better protected server

### New

- Every table of figures speaks the same language, in Explore, Plan and Compare this trip: the same hour header, the unit stated once, and a single colour scale for the wind, a softened Beaufort scale, also used on the route drawn on the map (#522).
- In Plan, an expanded leg shows all its steps side by side (hour and wind direction, wind, sea, current, speed), and a click on a column opens that step's detail, trimmed to what the table does not say: the bearing, the speed and what makes it up. On a wide panel, the detail sits beside the table (#522, #529).
- The sea state reads with the words and thresholds of the marine bulletins, the same in the leg list, in the alerts and in the assistant: "Moderate sea" from 1.25 m of significant wave height, "Rough sea" from 2.5 m, "Very rough sea" from 4 m (#523).
- The sea slows the boat in the passage times: a head sea clearly lengthens a passage, a following sea barely does, and each step's speed shows what the sea takes off it (#530).
- In Compare this trip, a finished variant frames the map on every compared route and opens the list of options (#528).
- In Explore, the wind direction flags the spread between models beyond 45°, and currents read like the sea: "Setting to" as arrows, then the speed (#522).
- A new boat archetype, the foiling IMOCA 60, to plan an ocean race; its polar is an estimate (#513).

### Fixes

- A current from the global model is no longer shown under the name of a tidal atlas where that atlas gives the water height but not the current (#524).
- A colour follows the figure on screen: two cells that read "1.5" are no longer one yellow and one blue, and a wind shown as "15" is called fresh like any 15 (#527).
- In Compare my spots, at a one-hour step, a cell is readable again: the gust goes under the speed and the sea keeps its height and direction, nothing cut off.
- In the table of steps, figures no longer slide past the left of the row names when it scrolls (#529).
- A step's direction is called "Bearing", no longer "Heading": it is the line drawn on the chart, without current or leeway, not a heading to steer (#531).
- A route longer than 1,500 nautical miles is refused with a message that says how to split it, instead of tying up the server (#516).
- In the assistant, a motor speed or threshold out of range is refused with the accepted range, instead of returning an absurd duration (#517).

### Behind the scenes

- Comparing a whole week of departures takes a tenth of a second of computation instead of six on a typical route (#515).
- The MCP server protects itself: capped request size, an Open-Meteo call budget that stops before the quota, a maximum time per tool and a status page (#518).
- A server deployment fails when the tidal atlases are not all there, instead of silently serving the global model in the passes (#519).
- The direction of flood and ebb is checked on every code change at reference passes of the open atlases, from the Elbe to the Bay of Fundy (#520).
- The app keeps fewer forecasts in memory on a phone, and asks for a route's tidal currents at the same time as the sea state (#521).

## 1.12.0 · 2026-11-03 · OhMyWind in Claude's official directory

### New

- OhMyWind is listed in Claude's official connector directory: the MCP server page opens on an "Add to Claude" button that adds it in one click, with no account and nothing to set up (#510).
- The press page adds Emmanuel van Deth's article in Multicoques Mag and Multihulls World, and the press release points to Claude's directory (#510).

### Behind the scenes

- In the assistant, the tool descriptions say what each tool does and returns, without dictating how the reply is written (#505).
- The privacy policy and the terms of use can also be read without JavaScript, the way app directory checkers read them (#509).
- The MCP server reports its own version, the site's, instead of its library's (#510).
- The site's description in search engines and link previews is no longer limited to French coasts (#510).

## 1.11.0 · 2026-10-21 · The sources behind each point, and OhMyWind on video

### New

- On the tidal stream map, the card of a point lists its sources: the one in use, the fallbacks, the missing ones and why, with a link to the registry. At the Strait of Messina, it points to the streams published by the Istituto Idrografico della Marina (#489).
- OhMyWind has a YouTube channel, at ohmywind.fr/youtube, and the MCP server page shows the demo video (#488).
- The press release reads in French, English, German, Italian and Spanish, with the assistant's new features and the entry to the Cap Innovation contest of the Paris Nautic Show (#490).

### Fixes

- A point on land no longer shows waves, stream or tide: the nearest sea used to answer up to ten kilometres inland (#482).
- In coves and rivers resolved by a fine atlas, such as the Locquirec cove, the stream is no longer hidden by the land mask (#483).
- In the assistant, the tide at a pass that the source describes poorly, such as the Strait of Messina, comes with a warning, as in the plan and on the map (#487).
- In the assistant, the link to ohmywind.fr says you can change the route or the departure time there (#484).
- The methodology contents lead straight to the Tidal streams page (#486).

### Behind the scenes

- The archiving of the BSH stream forecasts (German Bight, Elbe) is ready to run, to refine the atlases of that area later (#485).
- The server sync now handles images too (#492).

## 1.10.0 · 2026-10-17 · The MCP server answers sailors' questions

### New

- In your assistant, a passage fits in one view: the list of departures first, then the route on a map and the leg-by-leg detail of the chosen departure (#455).
- The assistant answers questions about a pass or a harbour entrance without planning a passage: time of slack water, strength and direction of the stream, high and low water, tidal coefficient (#478).
- Two ways to go, north or south of an island or to two destinations, are compared in a single request, departure by departure (#478).
- The assistant's answers come in your local time, with the weekday, and are shorter, so faster (#478).
- A route that cuts across land is refused before any computation, and the assistant is asked to redraw it at sea (#478).

### Fixes

- In the areas of the SHOM atlases, the stream no longer stays frozen around low water before flipping at once: it turns gradually through slack water, in the app as in the assistant (#479).
- In the assistant, a plan more than two days ahead starts with the weather model that reaches the date, which saves dozens of useless requests (#478).

## 1.9.0 · 2026-10-12 · Sail and oar dinghies, and a What's new page

### New

- A new boat type, the sail and oar dinghy (about 5 m), covers small open boats without a cabin (#447).
- A What's new page traces OhMyWind's releases. A discreet dot on the "i" button flags a new version (#466, #469).
- The "i" button opens an About page, with the way back at the top left as on the other pages, instead of a window to close. What's new is one of its sub-pages (#474).
- The October 2026 press release (in French) is on /presse/communique, at the top of the press page (#464).

### Fixes

- A plan beyond the seven days of forecast, or a comparison restored in the past, is computed by the server instead of failing, and GFS is always kept as the last resort (#462).
- Spots are easier to tap, the Explore pills are readable in the light theme, "Add a spot" is visible on Compare and the step strip fits the screen width (#463).
- The methodology points to the Boat tab for polars and tells the web app, the API and the MCP server apart (#460).
- The Explore hourly tables line up with the model column: no half-hidden column or day label after scrolling, and the line between two days keeps the same colour on every row; the boat picker in the plan shows readable names (#465).
- On Compare, the place search measures its distances from your spots; a departure yesterday reads "Yesterday", not "Today"; an arrival on the next day shows its day (#467).
- The boat picker button shows the boat's name, not its identifier; after "Cancel" on a route being drawn, the back button closes the comparison without leaving the plan (#469).
- "Adjust" opens the departure calendar straight away; on Compare, "Add a spot" moves into the "Spots" panel, whose pill fills while it is open; a fade at the bottom of its list shows there are more spots to scroll to (#473, #476).
- On Compare, a second tap on the selected spot, in the table or on the map, opens it in Explore; the selected row says so with "Explore ›" (#477).

### Behind the scenes

- Dead code is caught in continuous integration and the missing licence headers are added (#461).
- The GitHub agents get more room to carry a fix through (#448).

## 1.8.0 · 2026-10-11 · Tidal currents: the right source, or "unknown"

### New

- Tidal currents come from a cascade of atlases that reaches beyond France: BSH in the German Bight, Copernicus in the North Sea, along the Iberian coast and in the Mediterranean (#426, #428, #430).
- When no reliable source knows the current (the Rance, the tidal Seine, the edge of an atlas, a pass too narrow for the source), the plan shows "unknown current" rather than a wrong number (#450, #454).
- Offshore, where the tide is weak, the general circulation from the Copernicus global model answers instead (#453).
- A warning flags strong-current areas that the source in use describes poorly (#426, #435, #436).
- The methodology gains a Tidal currents sub-page, with a full-screen map of what the app uses at each point and the register of sources (#438, #440, #441, #442).
- On that map, a point's card shows the server's exact decision and the sources it set aside (#433, #456).

### Fixes

- A passage outside the AROME domain, at Gibraltar, in Portugal or in the Strait of Messina, no longer fails on a request error (#429).
- A point on land is reported as such instead of being given a current (#434).
- The card on the tidal map is readable on a phone (#427).
- The methodology map shows exactly what the server serves, unknown-current areas included (#452, #458).

### Behind the scenes

- Computed currents are checked against real observations, HF radars and current meters (#457).
- Norway and Iceland were explored, then left outside the served area, and Gibraltar is cut out of the Copernicus atlases (#437, #439, #451).

## 1.7.0 · 2026-09-18 · Compare this passage

### New

- At the bottom of the results, "Compare this passage" tries other departure times or up to three routes between the same points (#406, #407, #408, #410).
- A discovery card introduces both comparisons after your first plan (#410, #416).
- When Open-Meteo's free quota runs out, the message says which counter is reached and when it resets (#405).
- A Press page gathers the articles published about OhMyWind, and the About panel is reorganised (#403, #404).

### Fixes

- The computation's warnings are translated into the five languages (#414).
- Renaming a spot no longer reloads the page, and the day shown in the Explore table no longer lags behind (#414).
- A step's speed breakdown no longer passes tacking off as an effect of the sea (#415).
- Going back from a comparison returns to the plan without a pointless extra step (#417).

## 1.6.0 · 2026-09-12 · A menu, Compare my spots and clearer results

### New

- A menu at the top left leads to Explore, to Plan and to the new Compare my spots page, which sets your favourites side by side (#379).
- Plan results are redesigned: distance, duration and arrival at the head of the drawer, and the map cleared after computing (#397).
- On a phone, the plan map responds better to the finger: an accidental touch no longer adds a point, a removed point comes back with one tap and a point moves after a short hold (#401).
- Near the Atlantic coast, the SHOM atlas is only used within 500 m of its points, MARC takes over beyond, and the source is named under the currents table (#399).
- The Android app moves to version 1.1.0, with a monochrome icon for Android 13 themes and shortcuts to the planner and the settings (#305, #306, #307, #347, #386).

### Fixes

- The tide chart has an opaque background, high and low waters to the minute and a legend for the zero (#394).

### Behind the scenes

- The privacy policy names the Libramer association as data controller (#396).

## 1.5.0 · 2026-09-06 · Five languages, and the phone screen properly framed

### New

- The interface speaks French, English, German, Italian and Spanish, picked on the Configuration page (#368, #369, #374).
- The privacy policy is translated into the five languages, the methodology into English, and numbers follow the conventions of the chosen language (#369, #372).
- When the weather server wakes up, the computation restarts on its own (#376).
- The convention notes under the tables and in the plan make room for the data, the convention staying explained in the methodology (#367).
- The timeline can be dragged with the mouse as with a finger (#375).

### Fixes

- On iPhone, the search bar no longer slides under the camera, the status bar takes the theme's colour and the bottom of the screen has no empty band (#377, #378, #380, #381, #382).
- The iOS home screen icon is sharp (#371).
- Under engine, the speed breakdown shows the engine and not "polar + sea" (#373).
- Typing an upwind angle no longer changes the value mid-keystroke, and tables are no longer cut off at the bottom in Firefox on Mac (#375).
- The five languages fit on one line in the picker, abbreviated on a small screen (#383).

## 1.4.0 · 2026-09-03 · The steps of a leg, and the map offline

### New

- A leg unfolds into steps, as an average or in detail, in the panel as on the map (#351).
- A leg's average compass carries one ring for the wind and another for the current, and a step's alerts are raised on the average (#362, #363, #364, #365).
- Offline, the app says so and keeps the basemap already browsed (#349).
- Installing to the home screen shows screenshots of the app, and the page can be zoomed again (#352, #357).
- The Wind tab recalls the arrow convention (#358).

### Fixes

- A route draft gives way when you open the link to another route (#359).

### Behind the scenes

- Passage requests are sent compressed, and a single call covers the MARC currents of the whole corridor (#354, #355, #360, #361).
- The relay in front of the MCP server returns a readable error while the server sleeps, with a cache and metrics (#350).
- The interface colours rest on the design tokens (#356).

## 1.3.3 · 2026-09-02 · Faster, and the back button closes panels

### Fixes

- Android's back button closes the open panel instead of leaving the app (#314).
- An app update no longer reloads the page while you are using it (#316).
- The time offset shown is the one of the planned date, not of today (#310).
- The automatic location request fails silently instead of showing an error (#308).
- An unknown address shows a "not found" page instead of the map (#344).
- The search field is announced properly by screen readers (#328).

### Behind the scenes

- Computing a passage takes fewer requests, the fonts are served by OhMyWind and the documentation pages load on demand (#311, #312, #315, #318, #320, #321).
- The REST API becomes a package of its own, with a single marine adapter for REST and MCP, structured logging and bounded request costs (#317, #329, #331, #334, #337, #338).
- The passage engine is reorganised and the SHOM current prediction is vectorised (#335, #341, #345).

## 1.3.2 · 2026-09-01 · The app reopens on your last spot

### Fixes

- The app reopens on the last spot viewed instead of the first favourite (#302).
- The usage warning leaves the bottom of the plan for the About window, where it no longer takes the results' room (#299).

### Behind the scenes

- Commits are signed off automatically for the DCO (#304).

## 1.3.1 · 2026-08-27 · New OpenFreeMap basemap

### New

- A warning under each plan recalls that OhMyWind helps you decide without replacing navigation instruments (#292).

### Fixes

- The basemap moves to OpenFreeMap, with no key and no quota, since CARTO now stamps a watermark on its tiles for anonymous use (#295).
- In the dark theme, maritime boundaries are no longer drawn out at sea (#296).
- After a deployment, the app does switch to the new version instead of staying on the old one (#294).

### Behind the scenes

- The MCP tools remind assistants that waypoints must stay in the water, and every plan sent carries the usage warning (#287, #292).
- The cost of a window comparison is bounded: beyond it, the step widens instead of refusing (#293).
- The MCP server's home page shows a real session on video (#288, #290, #291).

## 1.3.0 · 2026-08-20 · Nautical chart, tacking and the AGPL licence

### New

- A nautical chart layer shows OpenSeaMap seamarks, and each waypoint gives the depth from EMODnet (#274).
- A leg tighter than your boat's upwind angle shows as "Close-hauled (tacking)" (#280, #282).
- The weather is read along the route at the pace of the boat's speed, no longer at a fixed 6 knots (#267).
- Engine speed can go up to 30 knots, and an out-of-range value is visibly clamped instead of being ignored (#265).
- The Android app moves to version 1.0.2, built for recent Android versions (#261, #273).

### Fixes

- The spinnaker douse threshold can be typed freely, without a stray zero (#270, #284).
- The plan drawer handle can be grabbed with a finger (#283).
- The model reordering help addresses you formally too, in French (#285).

### Behind the scenes

- The project moves to the AGPL-3.0-or-later licence, and contributions are made under the DCO (#263, #264).
- The triage and fix agents see images attached to issues (#271).

## 1.2.0 · 2026-08-14 · A more direct mobile plan, your custom polar first

### New

- On mobile, the plan panel opens straight on the results, with the actions folded above (#259).
- Your custom polar comes first in the boat picker (#258).
- The polar diagram extends down to a dead run, at 180° (#254).
- The boat's performance coefficient is shown on the plan page, with a revised default value (#248, #250).

### Fixes

- Points are centred in the visible part of the map, and the wind shows as soon as your position is known (#256, #257).
- A custom polar's boat takes precedence over the one remembered in the plan's address (#252).
- The page-switch button shrinks on small phones (#244).
- The whole French interface addresses you formally (#253).
- Icons have transparent corners, with a dedicated adaptive icon for Android (#249).

### Behind the scenes

- The Android app's signing fingerprints are up to date (#251, #255).

## 1.1.1 · 2026-08-13 · Full-screen app, licence and trademark

### Fixes

- The Android app installed from the Play Store opens full screen, without an address bar (#223).
- A long press on a value of the forecast table no longer takes you out of the app to Google search (#226).
- Spots and settings saved back in the OpenWind days are carried over automatically (#239).
- The banner announcing the name change goes away (#221).

### Behind the scenes

- The MIT licence is made explicit and a usage policy covers the OhMyWind trademark (#221).
- An automated agent triages new GitHub issues and proposes a fix when asked (#229, #233, #235, #237, #240, #245).

## 1.1.0 · 2026-08-07 · Import your boat's polar

### New

- You can import your boat's polar from a file, and download a sample file to see the format (#215, #217).
- The plan summary names the boat and where its polar comes from (#217).

### Fixes

- On mobile, the bottom of the screen is no longer hidden by the address bar, pinching outside the map no longer zooms the whole page and pulling down no longer reloads the app (#213).
- The guided tour says compass the right way in French (#216).

## 1.0.2 · 2026-08-06 · Weather models reordered with a finger

### New

- A Privacy page details the data the app processes, as the Play Store requires (#212).

### Fixes

- Weather models can be reordered with a finger on the Configuration page, Firefox Android included, by the handle or by a long press on the row (#206, #209).
- An installed app sees a new deployment at its next launch, instead of keeping the old version for up to four hours (#208).

### Behind the scenes

- The Android app declares its signing fingerprints ahead of the Play Store (#212).

## 1.0.1 · 2026-08-02 · OhMyWind in the official MCP registry

### New

- OhMyWind is listed in the official MCP server registry as fr.ohmywind/sailing-planner (#200).
- The description announces worldwide coverage thanks to ECMWF and GFS, the precision of the French atlases coming on top (#202).
- The installation guide covers clients that only speak stdio, through mcp-remote, and offers three sample questions (#198).
- The MCP tools are annotated as read-only, which helps assistants present them (#198).

### Behind the scenes

- The feedback tool, the server's only public write endpoint, is removed (#198).

## 1.0.0 · 2026-08-01 · OhMyWind's first public release

### New

- Draw a route on the map, pick a boat type or tune its polar, and OhMyWind estimates each leg's duration and its difficulty from 1 to 5, with the option to compare several departure times.
- For every point of the map, Explore shows wind, waves, tide and currents, with AROME by default and other weather models to rank on the Configuration page.
- On the French Atlantic coast, currents come from the SHOM and MARC atlases rather than the global model.
- The MCP server lets you ask your assistant (Claude, Le Chat and others) for a plan in plain language, with no account and no key.
- Place search favours what is near the map and finds sea names such as the Raz de Sein or the Goulet de Brest (#178).
- A "centre on me" button comes to the Explore and Plan maps, and your geolocation choice is remembered (#177, #180).
- Moving between Explore and Plan keeps the map view and happens without a reload (#182, #183).

### Fixes

- After too many requests, the message gives the real waiting time, and a limit reached at Open-Meteo no longer looks like a server outage (#186, #194).
- The plan banner responds to touch again (#187).

### Behind the scenes

- OpenWind becomes OhMyWind (#185, #193).
- The public server is hardened: rate limiting, bounded coordinates and security headers (#181, #187, #195).
- A Cloudflare Worker serves the MCP server under mcp.ohmywind.fr (#192).
