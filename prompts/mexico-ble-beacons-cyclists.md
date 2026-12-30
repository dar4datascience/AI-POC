# Mexico BLE Beacons for Cyclists — Research Prompts

Prompt variants for evaluating market entry of dual-protocol BLE beacons (Eddystone + iBeacon) targeting cyclists in Mexico. Designed for **AI-POC: Agentic Stack Showcase** using `openai/gpt-oss-20b` (or any tool-calling model on OpenRouter).

---

## 1. Master Prompt (Full Deep-Dive)

Use this in **CrewAI Lab**, **LangGraph Lab**, **Google ADK Lab**, or **OpenRouter Lab** for maximum depth.

```text
Conduct a market-entry feasibility study for selling BLE beacon sensors
(Eddystone + iBeacon dual-protocol) into Mexico, targeting cyclists as the
initial niche, with expansion potential to general asset/item tracking.

CONTEXT & HYPOTHESIS
- Initial thesis: existing BLE beacon options on Mercado Libre México and
  Amazon México are generic, not cyclist-curated; the cyclist segment is
  untapped. Validate or refute this with evidence.
- Product: compact BLE 5.x sensor beacon supporting Eddystone (UID/URL/TLM)
  and iBeacon frames, battery-powered, intended for mounting on bicycles.

RESEARCH OBJECTIVES
1. MARKET & COMPETITION (Mexico): size and growth of the cycling market
   (bike sales, commuting/city-bike boom, gravel/MTB segments); current
   BLE tracker/beacon offerings on Mercado Libre MX and Amazon MX with
   approximate price points in MXN; gaps a cyclist-specific product could fill.
2. COEXISTENCE PLATFORMS — critical constraint analysis: explain what it
   actually takes for a beacon to be findable in (a) iPhone "Find My" app /
   Items tab and (b) Android "Find Hub". Cover Apple MFi + Find My accessory
   program requirements and Google Find Hub Network (FHN/Fast Pair)
   certification, timelines, and costs. Conclude whether an "open format"
   self-configurable beacon is possible without certification, and what the
   realistic fallback is (proprietary companion app using standard BLE scan).
3. CHINA SOURCING & WHITE-LABEL: identify viable Shenzhen sourcing channels
   (Alibaba/Global Sources OEMs, beacon specialists) offering private-label
   customization (logo, firmware, enclosure); typical MOQ, unit costs at
   100/500/1000-unit tiers, NRE/tooling fees, and lead times.
4. MEXICO IMPORT & REGULATORY: landed-cost factors — freight/express from
   China, import duties + IVA (16%), IMMEX/regime options, and Mexican
   type-approval/homologación requirements (IFT) for 2.4GHz BLE devices;
   whether CE/FCC certs from the Chinese factory are transferable.
5. UNIT ECONOMICS: build a landed-cost model (BOM + assembly + freight +
   duties + platform fees) vs. a target MXN retail price of $299–$599;
   estimate gross margin at 200 and 1000 units.

REQUIRED OUTPUT
- Executive summary with a clear GO / GO-WITH-CONDITIONS / NO-GO verdict.
- Key findings each tied to at least one source URL.
- Risks & counterpoints (e.g., certification lock-in, Eddystone ecosystem
  decay, Mercado Libre price competition, cyclist willingness-to-pay).
- Prioritized recommendations (next 90 days).
- Sources list with URLs. Flag any claim you could not verify.
```

---

## 2. Short Arena Variant (Fast 3-Way Comparison)

Use this in the **Head-to-Head Arena** tab when running CrewAI, LangGraph, and Google ADK side-by-side.

```text
Feasibility study: selling dual-protocol BLE beacons (Eddystone + iBeacon)
for cyclists in Mexico. Cover: (1) Mexican cycling market size and current
Mercado Libre/Amazon MX beacon competition with MXN price points;
(2) the real requirements for appearing in iPhone Find My vs Android Find
Hub — is open-format self-configuration possible without Apple MFi / Google
FHN certification?; (3) 2–3 China white-label sourcing options with MOQ and
unit costs; (4) import duties/IVA + IFT homologación for BLE devices;
(5) landed-cost vs $299–599 MXN retail margin estimate. Output: verdict
(GO/CONDITIONAL/NO-GO), key findings with source URLs, risks,
recommendations.
```
