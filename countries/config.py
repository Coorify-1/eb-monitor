"""Settings of the country risk method. Every number of the method is here.

Score = weighted mean of six pillars, each 0 (low risk) to 100 (high risk).
A pillar with no data is left out and the weights of the others are scaled up;
a country needs at least MIN_PILLARS pillars to get a score.
"""

# ------------------------------------------------------------------ pillars and weights
PILLARS = [
    "Political stability",
    "Security",
    "Economy and debt",
    "Institutions",
    "Sanctions and trade",
    "Energy and supply",
]
WEIGHTS = [0.20, 0.20, 0.20, 0.15, 0.15, 0.10]
MIN_PILLARS = 4

# ------------------------------------------------------------------ World Bank (no key)
WB_API = "https://api.worldbank.org/v2/country/all/indicator/{code}"
# Worldwide Governance Indicators (source 3). Two spellings are tried, the API has used both.
WGI = {
    "pv": ["GOV_WGI_PV.EST", "PV.EST"],  # political stability and absence of violence
    "va": ["GOV_WGI_VA.EST", "VA.EST"],  # voice and accountability
    "ge": ["GOV_WGI_GE.EST", "GE.EST"],  # government effectiveness
    "rq": ["GOV_WGI_RQ.EST", "RQ.EST"],  # regulatory quality
    "rl": ["GOV_WGI_RL.EST", "RL.EST"],  # rule of law
    "cc": ["GOV_WGI_CC.EST", "CC.EST"],  # control of corruption
}
WGI_SOURCE = 3
# World Development Indicators (source 2)
WDI = {
    "pop": "SP.POP.TOTL",
    "battle": "VC.BTL.DETH",          # battle-related deaths (UCDP)
    "homicide": "VC.IHR.PSRC.P5",     # intentional homicides per 100,000
    "reserves": "FI.RES.TOTL.MO",     # reserves in months of imports
    "fuel_imp": "TM.VAL.FUEL.ZS.UN",  # fuel, % of merchandise imports
    "fuel_exp": "TX.VAL.FUEL.ZS.UN",  # fuel, % of merchandise exports
    "elec": "EG.ELC.ACCS.ZS",         # access to electricity, % of population
    # fall-backs when the IMF cannot be read
    "wb_debt": "GC.DOD.TOTL.GD.ZS",
    "wb_infl": "FP.CPI.TOTL.ZG",
    "wb_growth": "NY.GDP.MKTP.KD.ZG",
    "wb_ca": "BN.CAB.XOKA.GD.ZS",
}
# values older than this many years are not used (battle deaths older than this count as none)
MAX_AGE_YEARS = 6
BATTLE_MAX_AGE = 3
# conflicts that UCDP records under another country: the battle deaths of that country are used too
# (the Gaza war is coded under Israel, so the Palestinian territories show none of their own)
CONFLICT_ALSO = {"PS": "IL"}

# ------------------------------------------------------------------ IMF World Economic Outlook (no key)
IMF_API = "https://www.imf.org/external/datamapper/api/v1/{code}"
IMF = {
    "debt": "GGXWDG_NGDP",   # general government gross debt, % of GDP
    "infl": "PCPIPCH",       # inflation, average consumer prices, %
    "growth": "NGDP_RPCH",   # real GDP growth, %
    "ca": "BCA_NGDPD",       # current account balance, % of GDP
}

# ------------------------------------------------------------------ scales: value -> risk 0..100 (linear, clipped)
# (value at risk 0, value at risk 100)
SCALE = {
    "wgi": (2.5, -2.5),       # WGI estimate: +2.5 best, -2.5 worst
    "debt": (30, 150),
    "infl": (3, 40),
    "growth": (6, -5),
    "ca": (4, -12),
    "reserves": (9, 1),
    "homicide_log": (0.0, 1.7),   # log10(rate per 100k): 1 -> 0, 50 -> 100
    "battle_log": (0.0, 3.0),     # log10(1 + deaths per million): 0 -> 0, 1000 -> 100
    "fuel_imp": (5, 35),
    "fuel_exp": (25, 90),
    "elec": (100, 50),
}

# ------------------------------------------------------------------ sanctions
# Official lists. Each is optional: a list that cannot be read keeps its last good counts.
OFAC_SDN = [
    "https://sanctionslistservice.ofac.treas.gov/api/PublicationPreview/exports/SDN.CSV",
    "https://www.treasury.gov/ofac/downloads/sdn.csv",
]
EU_LIST = [
    "https://webgate.ec.europa.eu/fsd/fsf/public/files/csvFullSanctionsList_1_1/content?token=dG9rZW4tMjAxNw",
]
UN_LIST = [
    "https://scsanctions.un.org/resources/xml/en/consolidated.xml",
]
UK_LIST = [
    "https://sanctionslist.fcdo.gov.uk/docs/UK-Sanctions-List.csv",
]

# OFAC program code (start of the code) -> country. Thematic programs (terrorism, narcotics, cyber...) are not counted.
OFAC_PROGRAMS = {
    "IRAN": "IR", "IFSR": "IR", "IRGC": "IR",
    "RUSSIA": "RU", "UKRAINE": "RU", "CAATSA - RUSSIA": "RU", "CAATSA-RUSSIA": "RU",
    "BELARUS": "BY", "VENEZUELA": "VE", "CUBA": "CU",
    "DPRK": "KP", "NKSPEA": "KP", "SYRIA": "SY", "PAARSSR": "SY",
    "IRAQ": "IQ", "LEBANON": "LB", "LIBYA": "LY", "SOMALIA": "SO",
    "SUDAN": "SD", "SOUTH SUDAN": "SS", "CAR": "CF", "DRCONGO": "CD",
    "YEMEN": "YE", "MALI": "ML", "NICARAGUA": "NI", "BURMA": "MM",
    "ETHIOPIA": "ET", "ZIMBABWE": "ZW", "AFGHANISTAN": "AF", "HAITI": "HT",
}
# EU programme codes are ISO3; these EU codes point at another country than their name
EU_PROGRAMME_FIX = {"UKR": "RU"}  # "Ukraine territorial integrity" targets Russia's actions
# UN list types -> country
UN_LISTS = {
    "DPRK": "KP", "IRAN": "IR", "LIBYA": "LY", "SOMALIA": "SO", "AL-SHABAAB": "SO",
    "DRC": "CD", "CAR": "CF", "SUDAN": "SD", "SOUTH SUDAN": "SS", "YEMEN": "YE",
    "IRAQ": "IQ", "LEBANON": "LB", "HAITI": "HT", "GUINEA-BISSAU": "GW", "MALI": "ML",
    "TALIBAN": "AF", "1988": "AF",
}
# UK regime names that are not a plain country name
UK_REGIME_FIX = {
    "russia": "RU", "iran (nuclear)": "IR", "iran": "IR", "democratic people's republic of korea": "KP",
    "global anti-corruption": "", "global human rights": "", "cyber": "", "counter-terrorism": "",
    "chemical weapons": "", "isil (da'esh) and al-qaida": "", "afghanistan": "AF", "myanmar": "MM",
    "republic of guinea": "GN", "guinea": "GN", "guinea-bissau": "GW", "bosnia and herzegovina": "BA",
}

# detail published per country (docs/countries/sanctions/XX.json): most recent designations kept per authority
SANC_DETAIL_KEEP = 50
SANC_DETAIL_DIR = "docs/countries/sanctions"
# official place to see every name and measure
SANC_LINKS = {
    "US": "https://sanctionssearch.ofac.treas.gov/",
    "EU": "https://www.sanctionsmap.eu/",
    "UN": "https://main.un.org/securitycouncil/en/content/un-sc-consolidated-list",
    "UK": "https://www.gov.uk/government/publications/the-uk-sanctions-list",
}

# status -> points of the sanctions pillar, before the listings bonus
STATUS_POINTS = {"none": 0, "targeted": 35, "sectoral": 70, "comprehensive": 92}
STATUS_ORDER = ["none", "targeted", "sectoral", "comprehensive"]
LISTINGS_BONUS_MAX = 15   # + up to 15 points for many listings (log scale, 10,000 listings = max)

# ------------------------------------------------------------------ output
EDITION_FMT = "Edition of {d} {m} {y}"
MONTHS = ["Jan", "Feb", "Mar", "Apr", "May", "Jun", "Jul", "Aug", "Sep", "Oct", "Nov", "Dec"]
UA = "Mozilla/5.0 (compatible; EconomicBearingsBot/1.0; country risk page)"
