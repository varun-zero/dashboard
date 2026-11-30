"""Curated library of high-signal Tier-1 English podcasts, creator watchlists, and trending niche hashtag packs."""
from __future__ import annotations

from typing import Any

FAMOUS_PODCASTS: list[dict[str, Any]] = [
    # Comedy & Culture
    {
        "id": "jre",
        "name": "The Joe Rogan Experience",
        "host": "Joe Rogan",
        "handle": "@JoeRogan",
        "canonical_handle": "@joerogan",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["joerogan", "jre", "podcastclips", "mma", "comedy"],
    },
    {
        "id": "theovon",
        "name": "This Past Weekend",
        "host": "Theo Von",
        "handle": "@TheoVon",
        "canonical_handle": "@TheoVon",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["theovon", "thispastweekend", "comedyclips", "storytime"],
    },
    {
        "id": "flagrant",
        "name": "Flagrant",
        "host": "Andrew Schulz & Akaash Singh",
        "handle": "@Flagrant",
        "canonical_handle": "@OfficialFlagrant",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["flagrant", "andrewschulz", "comedyclips", "debateclips"],
    },
    {
        "id": "impaulsive",
        "name": "IMPAULSIVE",
        "host": "Logan Paul",
        "handle": "@Impaulsive",
        "canonical_handle": "@Impaulsive",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["impaulsive", "loganpaul", "podcastclips", "popculture"],
    },
    {
        "id": "badfriends",
        "name": "Bad Friends",
        "host": "Bobby Lee & Andrew Santino",
        "handle": "@BadFriends",
        "canonical_handle": "@BadFriends",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["badfriends", "bobbylee", "andrewsantino", "comedyclips"],
    },
    {
        "id": "killtony",
        "name": "Kill Tony",
        "host": "Tony Hinchcliffe",
        "handle": "@KillTony",
        "canonical_handle": "@KillTony",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["killtony", "standupcomedy", "comedyclips"],
    },
    {
        "id": "tigerbelly",
        "name": "TigerBelly",
        "host": "Bobby Lee",
        "handle": "@TigerBelly",
        "canonical_handle": "@TigerBelly",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["tigerbelly", "bobbylee", "comedyclips"],
    },
    {
        "id": "ymh",
        "name": "Your Mom's House",
        "host": "Tom Segura & Christina P",
        "handle": "@YMHStudios",
        "canonical_handle": "@YMHStudios",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["tomsegura", "ymh", "comedyclips"],
    },
    {
        "id": "conan",
        "name": "Conan O'Brien Needs A Friend",
        "host": "Conan O'Brien",
        "handle": "@TeamCoco",
        "canonical_handle": "@TeamCoco",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["conanobrien", "teamcoco", "comedyclips", "interviewclips"],
    },
    {
        "id": "mattandshane",
        "name": "Matt & Shane's Secret Podcast",
        "host": "Shane Gillis & Matt McCusker",
        "handle": "@MSSPodcast",
        "canonical_handle": "@MSSPodcast",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["shanegillis", "mssp", "comedyclips", "storytime"],
    },
    {
        "id": "smartless",
        "name": "SmartLess",
        "host": "Jason Bateman, Sean Hayes & Will Arnett",
        "handle": "@SmartLess",
        "canonical_handle": "@SmartLess",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["smartless", "comedyclips", "celebrityinterview", "popculture"],
    },
    {
        "id": "hotones",
        "name": "First We Feast / Hot Ones",
        "host": "Sean Evans",
        "handle": "@FirstWeFeast",
        "canonical_handle": "@FirstWeFeast",
        "category": "Comedy & Culture",
        "channel_fit": "castcutsfm",
        "tags": ["hotones", "interviewclips", "popculture"],
    },
    # Mindset, Psychology & Interviews
    {
        "id": "modernwisdom",
        "name": "Modern Wisdom",
        "host": "Chris Williamson",
        "handle": "@ChrisWilliamson",
        "canonical_handle": "@ChrisWillx",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["modernwisdom", "chriswilliamson", "psychologyfacts", "datingadvice"],
    },
    {
        "id": "doac",
        "name": "The Diary Of A CEO",
        "host": "Steven Bartlett",
        "handle": "@DiaryOfACEO",
        "canonical_handle": "@TheDiaryOfACEO",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["diaryofaceo", "stevenbartlett", "mindsetshift", "psychologyfacts"],
    },
    {
        "id": "huberman",
        "name": "Huberman Lab",
        "host": "Dr. Andrew Huberman",
        "handle": "@hubermanlab",
        "canonical_handle": "@hubermanlab",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["hubermanlab", "neuroscience", "healthscience", "biohacking"],
    },
    {
        "id": "shawnryan",
        "name": "Shawn Ryan Show",
        "host": "Shawn Ryan",
        "handle": "@ShawnRyanShow",
        "canonical_handle": "@ShawnRyanShow",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["shawnryanshow", "storytime", "interviewclips"],
    },
    {
        "id": "jayshetty",
        "name": "On Purpose",
        "host": "Jay Shetty",
        "handle": "@JayShettyPodcast",
        "canonical_handle": "@JayShettyPodcast",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["jayshetty", "relationships", "mindsetshift"],
    },
    {
        "id": "impacttheory",
        "name": "Impact Theory",
        "host": "Tom Bilyeu",
        "handle": "@TomBilyeu",
        "canonical_handle": "@TomBilyeu",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["impacttheory", "mindsetshift", "businessadvice"],
    },
    {
        "id": "melrobbins",
        "name": "The Mel Robbins Podcast",
        "host": "Mel Robbins",
        "handle": "@melrobbins",
        "canonical_handle": "@melrobbins",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["melrobbins", "psychologyfacts", "selfimprovement"],
    },
    {
        "id": "peterattia",
        "name": "The Drive",
        "host": "Dr. Peter Attia",
        "handle": "@PeterAttiaMD",
        "canonical_handle": "@PeterAttiaMD",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["longevity", "healthscience", "biohacking", "podcastclips"],
    },
    {
        "id": "timferriss",
        "name": "The Tim Ferriss Show",
        "host": "Tim Ferriss",
        "handle": "@timferriss",
        "canonical_handle": "@timferriss",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["timferriss", "productivity", "mindsetshift", "interviewclips"],
    },
    {
        "id": "jocko",
        "name": "Jocko Podcast",
        "host": "Jocko Willink",
        "handle": "@JockoPodcastOfficial",
        "canonical_handle": "@JockoPodcastOfficial",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["jockowillink", "leadership", "discipline", "mindsetshift"],
    },
    {
        "id": "richroll",
        "name": "The Rich Roll Podcast",
        "host": "Rich Roll",
        "handle": "@richroll",
        "canonical_handle": "@richroll",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["richroll", "longevity", "healthscience", "mindsetshift"],
    },
    {
        "id": "foundmyfitness",
        "name": "FoundMyFitness",
        "host": "Dr. Rhonda Patrick",
        "handle": "@FoundMyFitness",
        "canonical_handle": "@FoundMyFitness",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["rhondapatrick", "longevity", "biohacking", "healthscience"],
    },
    {
        "id": "lewishowes",
        "name": "The School of Greatness",
        "host": "Lewis Howes",
        "handle": "@lewishowes",
        "canonical_handle": "@lewishowes",
        "category": "Mindset & Interviews",
        "channel_fit": "castcutsfm",
        "tags": ["lewishowes", "relationships", "psychologyfacts", "mindsetshift"],
    },
    # Business, Finance & Debate
    {
        "id": "pbd",
        "name": "PBD Podcast",
        "host": "Patrick Bet-David",
        "handle": "@PBDPodcast",
        "canonical_handle": "@PBDPodcast",
        "category": "Business & Debate",
        "channel_fit": "castcutsfm",
        "tags": ["pbdpodcast", "debateclips", "businessadvice", "hottake"],
    },
    {
        "id": "hormozi",
        "name": "The Game",
        "host": "Alex Hormozi",
        "handle": "@AlexHormozi",
        "canonical_handle": "@AlexHormozi",
        "category": "Business & Debate",
        "channel_fit": "castcutsfm",
        "tags": ["alexhormozi", "businessadvice", "entrepreneurship", "sales"],
    },
    {
        "id": "icedcoffeehour",
        "name": "The Iced Coffee Hour",
        "host": "Graham Stephan & Jack Selby",
        "handle": "@TheIcedCoffeeHour",
        "canonical_handle": "@TheIcedCoffeeHour",
        "category": "Business & Debate",
        "channel_fit": "castcutsfm",
        "tags": ["icedcoffeehour", "moneyadvice", "interviewclips"],
    },
    {
        "id": "colinandsamir",
        "name": "The Colin and Samir Show",
        "host": "Colin & Samir",
        "handle": "@ColinandSamir",
        "canonical_handle": "@ColinandSamir",
        "category": "Business & Debate",
        "channel_fit": "castcutsfm",
        "tags": ["creatoreconomy", "youtube", "founderstory"],
    },
    {
        "id": "mfm",
        "name": "My First Million",
        "host": "Sam Parr & Shaan Puri",
        "handle": "@MyFirstMillionPod",
        "canonical_handle": "@MyFirstMillionPod",
        "category": "Business & Debate",
        "channel_fit": "bytecutsfm",
        "tags": ["myfirstmillion", "startupadvice", "founderstory", "businessadvice"],
    },
    {
        "id": "codiesanchez",
        "name": "BigDeal Podcast",
        "host": "Codie Sanchez",
        "handle": "@CodieSanchezCT",
        "canonical_handle": "@CodieSanchezCT",
        "category": "Business & Debate",
        "channel_fit": "castcutsfm",
        "tags": ["codiesanchez", "smallbusiness", "moneyadvice", "entrepreneurship"],
    },
    {
        "id": "danmartell",
        "name": "The Dan Martell Podcast",
        "host": "Dan Martell",
        "handle": "@danmartell",
        "canonical_handle": "@danmartell",
        "category": "Business & Debate",
        "channel_fit": "bytecutsfm",
        "tags": ["danmartell", "saas", "businessadvice", "sales"],
    },
    {
        "id": "founderspod",
        "name": "Founders Podcast",
        "host": "David Senra",
        "handle": "@FoundersPodcast",
        "canonical_handle": "@FoundersPodcast",
        "category": "Business & Debate",
        "channel_fit": "bytecutsfm",
        "tags": ["founderspodcast", "founderstory", "startupadvice", "businesshistory"],
    },
    {
        "id": "acquired",
        "name": "Acquired",
        "host": "Ben Gilbert & David Rosenthal",
        "handle": "@AcquiredFM",
        "canonical_handle": "@AcquiredFM",
        "category": "Business & Debate",
        "channel_fit": "bytecutsfm",
        "tags": ["acquired", "businesshistory", "founderstory", "techbusiness"],
    },
    # Tech, AI & Founders
    {
        "id": "lexfridman",
        "name": "Lex Fridman Podcast",
        "host": "Lex Fridman",
        "handle": "@LexFridman",
        "canonical_handle": "@lexfridman",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["lexfridman", "ai", "technews", "podcastclips"],
    },
    {
        "id": "allin",
        "name": "All-In Podcast",
        "host": "Chamath, Jason, Sacks & Friedberg",
        "handle": "@allin",
        "canonical_handle": "@allin",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["allinpodcast", "startupadvice", "technews", "debateclips"],
    },
    {
        "id": "dwarkesh",
        "name": "Dwarkesh Podcast",
        "host": "Dwarkesh Patel",
        "handle": "@DwarkeshPatel",
        "canonical_handle": "@DwarkeshPatel",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["dwarkesh", "ai", "llm", "technews"],
    },
    {
        "id": "ycombinator",
        "name": "Y Combinator",
        "host": "Garry Tan & YC Partners",
        "handle": "@YCombinator",
        "canonical_handle": "@ycombinator",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["ycombinator", "startupadvice", "saas", "founderstory"],
    },
    {
        "id": "fireship",
        "name": "Fireship",
        "host": "Jeff Delaney",
        "handle": "@Fireship",
        "canonical_handle": "@Fireship",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["fireship", "coding", "technews", "aitools"],
    },
    {
        "id": "mattwolfe",
        "name": "Matt Wolfe (FutureTools)",
        "host": "Matt Wolfe",
        "handle": "@MattWolfe",
        "canonical_handle": "@mreflow",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["aitools", "technews", "llm"],
    },
    {
        "id": "networkchuck",
        "name": "NetworkChuck",
        "host": "Chuck Keith",
        "handle": "@NetworkChuck",
        "canonical_handle": "@NetworkChuck",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["coding", "localai", "cybersecurity", "technews"],
    },
    {
        "id": "wesroth",
        "name": "Wes Roth",
        "host": "Wes Roth",
        "handle": "@WesRoth",
        "canonical_handle": "@WesRoth",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["aitools", "llm", "technews"],
    },
    {
        "id": "gregisenberg",
        "name": "Startup Ideas Podcast",
        "host": "Greg Isenberg",
        "handle": "@GregIsenberg",
        "canonical_handle": "@GregIsenberg",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["saas", "startupadvice", "aitools", "founderstory"],
    },
    {
        "id": "theo",
        "name": "Theo - t3.gg",
        "host": "Theo Browne",
        "handle": "@Theo",
        "canonical_handle": "@t3dotgg",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["coding", "technews", "saas", "ai"],
    },
    {
        "id": "bg2pod",
        "name": "BG2 Pod",
        "host": "Brad Gerstner & Bill Gurley",
        "handle": "@BG2Pod",
        "canonical_handle": "@BG2Pod",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["bg2pod", "ai", "venturecapital", "technews"],
    },
    {
        "id": "a16z",
        "name": "a16z Podcast",
        "host": "Andreessen Horowitz",
        "handle": "@a16z",
        "canonical_handle": "@a16z",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["a16z", "ai", "startupadvice", "venturecapital"],
    },
    {
        "id": "primetimeagen",
        "name": "ThePrimeTime",
        "host": "Michael Paulson",
        "handle": "@ThePrimeTimeagen",
        "canonical_handle": "@ThePrimeTimeagen",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["coding", "softwareengineering", "rustlang", "technews"],
    },
    {
        "id": "waveform",
        "name": "Waveform Podcast (MKBHD)",
        "host": "Marques Brownlee & Andrew Manganelli",
        "handle": "@Waveform",
        "canonical_handle": "@WVFRM",
        "category": "Tech & AI",
        "channel_fit": "bytecutsfm",
        "tags": ["mkbhd", "waveform", "technews", "gadgets"],
    },
    # Sports & Pop Culture
    {
        "id": "clubshayshay",
        "name": "Club Shay Shay",
        "host": "Shannon Sharpe",
        "handle": "@ClubShayShay",
        "canonical_handle": "@ClubShayShay",
        "category": "Sports & Pop Culture",
        "channel_fit": "castcutsfm",
        "tags": ["clubshayshay", "shannonsharpe", "interviewclips", "sportspodcast"],
    },
    {
        "id": "newheights",
        "name": "New Heights",
        "host": "Jason & Travis Kelce",
        "handle": "@newheightshow",
        "canonical_handle": "@newheightshow",
        "category": "Sports & Pop Culture",
        "channel_fit": "castcutsfm",
        "tags": ["newheights", "nfl", "sportspodcast", "comedyclips"],
    },
    {
        "id": "nightcap",
        "name": "Nightcap",
        "host": "Shannon Sharpe & Chad Ochocinco",
        "handle": "@NightcapShow_",
        "canonical_handle": "@NightcapShow_",
        "category": "Sports & Pop Culture",
        "channel_fit": "castcutsfm",
        "tags": ["nightcap", "sportspodcast", "debateclips", "hottake"],
    },
    {
        "id": "bussin",
        "name": "Bussin' With The Boys",
        "host": "Will Compton & Taylor Lewan",
        "handle": "@BussinWithTheBoys",
        "canonical_handle": "@BussinWithTheBoys",
        "category": "Sports & Pop Culture",
        "channel_fit": "castcutsfm",
        "tags": ["bussinwiththeboys", "sportspodcast", "storytime", "interviewclips"],
    },
]


HASHTAG_PACKS: list[dict[str, Any]] = [
    {
        "id": "podcast_debates",
        "label": "Podcast Debates & Hot Takes",
        "channel_fit": "castcutsfm",
        "description": "High-tension debate moments, contrarian takes, and heated studio exchanges.",
        "hashtags": [
            "podcastclips",
            "debateclips",
            "modernwisdom",
            "flagrant",
            "pbdpodcast",
            "hottake",
            "unpopularopinion",
        ],
    },
    {
        "id": "comedy_storytime",
        "label": "Comedy & Storytime Podcasts",
        "channel_fit": "castcutsfm",
        "description": "Wild comic storytelling, stand-up banter, and viral punchlines.",
        "hashtags": [
            "theovon",
            "joerogan",
            "badfriends",
            "killtony",
            "shanegillis",
            "comedyclips",
            "standupcomedy",
        ],
    },
    {
        "id": "mindset_psych",
        "label": "Mindset, Psychology & Relationships",
        "channel_fit": "castcutsfm",
        "description": "Actionable psychology, dating dynamics, and human behavior insights with high share rates.",
        "hashtags": [
            "diaryofaceo",
            "chriswilliamson",
            "melrobbins",
            "psychologyfacts",
            "datingadvice",
            "mindsetshift",
            "relationships",
        ],
    },
    {
        "id": "science_biohacking",
        "label": "Science, Biohacking & Longevity",
        "channel_fit": "castcutsfm",
        "description": "Evidence-backed neuroscience, sleep, nutrition, and longevity protocols.",
        "hashtags": [
            "hubermanlab",
            "neuroscience",
            "longevity",
            "biohacking",
            "healthscience",
            "peterattia",
            "rhondapatrick",
        ],
    },
    {
        "id": "sports_pop_culture",
        "label": "Sports & Pop Culture Interviews",
        "channel_fit": "castcutsfm",
        "description": "Breakout athlete interviews, viral locker-room stories, and sports hot takes.",
        "hashtags": [
            "clubshayshay",
            "newheights",
            "nightcap",
            "sportspodcast",
            "interviewclips",
            "hotones",
            "shawnryanshow",
        ],
    },
    {
        "id": "tech_ai_builders",
        "label": "AI Tools, Coding & Local LLMs",
        "channel_fit": "bytecutsfm",
        "description": "Fast developer breakdowns, AI benchmarks, open-source models, and shipping tools.",
        "hashtags": [
            "aitools",
            "localai",
            "llm",
            "coding",
            "technews",
            "fireship",
            "aiagents",
        ],
    },
    {
        "id": "founders_money",
        "label": "Startups, SaaS & Venture Capital",
        "channel_fit": "bytecutsfm",
        "description": "Founder war stories, SaaS revenue math, VC theses, and sharp business teardowns.",
        "hashtags": [
            "ycombinator",
            "saas",
            "startupadvice",
            "founderstory",
            "allinpodcast",
            "bg2pod",
            "venturecapital",
        ],
    },
    {
        "id": "creator_sales_playbooks",
        "label": "Creator Economy, Sales & Money Math",
        "channel_fit": "bytecutsfm",
        "description": "Tactical monetization math, creator growth teardowns, and small-business cashflow.",
        "hashtags": [
            "alexhormozi",
            "creatoreconomy",
            "codiesanchez",
            "myfirstmillion",
            "businessadvice",
            "moneyadvice",
            "entrepreneurship",
        ],
    },
]


WATCHLIST_PACKS: list[dict[str, Any]] = [
    {
        "id": "castcutsfm",
        "label": "CastCutsFM Flagship (8)",
        "channel_fit": "castcutsfm",
        "description": "Highest-velocity English interview and comedy podcast Shorts channels.",
        "handles": [
            "@Flagrant",
            "@TheoVon",
            "@ChrisWilliamson",
            "@DiaryOfACEO",
            "@LexFridman",
            "@JoeRogan",
            "@Impaulsive",
            "@ShawnRyanShow",
        ],
    },
    {
        "id": "comedy_power",
        "label": "Comedy Podcasts (8)",
        "channel_fit": "castcutsfm",
        "description": "Stand-up banter, roast moments, and fast storytime punchlines.",
        "handles": [
            "@TheoVon",
            "@Flagrant",
            "@BadFriends",
            "@KillTony",
            "@TigerBelly",
            "@YMHStudios",
            "@TeamCoco",
            "@MSSPodcast",
        ],
    },
    {
        "id": "mindset_interviews",
        "label": "Mindset & Science (8)",
        "channel_fit": "castcutsfm",
        "description": "Psychology, neuroscience, health optimization, and deep interviews.",
        "handles": [
            "@ChrisWilliamson",
            "@DiaryOfACEO",
            "@hubermanlab",
            "@ShawnRyanShow",
            "@melrobbins",
            "@PeterAttiaMD",
            "@FoundMyFitness",
            "@timferriss",
        ],
    },
    {
        "id": "business_debate",
        "label": "Business & Debate (7)",
        "channel_fit": "castcutsfm",
        "description": "Contrarian business takes, cashflow playbooks, and founder interviews.",
        "handles": [
            "@PBDPodcast",
            "@AlexHormozi",
            "@TheIcedCoffeeHour",
            "@allin",
            "@MyFirstMillionPod",
            "@CodieSanchezCT",
            "@FoundersPodcast",
        ],
    },
    {
        "id": "sports_culture",
        "label": "Sports & Culture (6)",
        "channel_fit": "castcutsfm",
        "description": "Breakout athlete interviews, viral hot takes, and pop culture clips.",
        "handles": [
            "@ClubShayShay",
            "@newheightshow",
            "@NightcapShow_",
            "@BussinWithTheBoys",
            "@FirstWeFeast",
            "@SmartLess",
        ],
    },
    {
        "id": "bytecutsfm",
        "label": "ByteCutsFM Tech & AI (8)",
        "channel_fit": "bytecutsfm",
        "description": "Fast developer, AI tooling, and startup engineering Shorts channels.",
        "handles": [
            "@Fireship",
            "@MattWolfe",
            "@NetworkChuck",
            "@WesRoth",
            "@GregIsenberg",
            "@Theo",
            "@YCombinator",
            "@ThePrimeTimeagen",
        ],
    },
    {
        "id": "ai_founders_vc",
        "label": "AI Research & VC (7)",
        "channel_fit": "bytecutsfm",
        "description": "Frontier AI interviews, venture theses, and deep tech strategy.",
        "handles": [
            "@DwarkeshPatel",
            "@LexFridman",
            "@BG2Pod",
            "@a16z",
            "@allin",
            "@AcquiredFM",
            "@Waveform",
        ],
    },
]


# Flattened high-signal lookups consumed directly by backend/app/services/research.py
HIGH_SIGNAL_PODCAST_HANDLES: tuple[str, ...] = tuple(
    dict.fromkeys(str(entry["handle"]) for entry in FAMOUS_PODCASTS)
)

TRENDING_NICHE_HASHTAGS: dict[str, tuple[str, ...]] = {
    "castcutsfm": tuple(
        dict.fromkeys(
            tag
            for pack in HASHTAG_PACKS
            if pack["channel_fit"] == "castcutsfm"
            for tag in pack["hashtags"]
        )
    ),
    "bytecutsfm": tuple(
        dict.fromkeys(
            tag
            for pack in HASHTAG_PACKS
            if pack["channel_fit"] == "bytecutsfm"
            for tag in pack["hashtags"]
        )
    ),
}


def get_canonical_handle_aliases() -> dict[str, str]:
    """Return lowercase alias -> canonical YouTube @handle mappings from the podcast library."""
    aliases: dict[str, str] = {}
    for entry in FAMOUS_PODCASTS:
        display = str(entry["handle"]).strip()
        canonical = str(entry["canonical_handle"]).strip()
        if display.lower() != canonical.lower():
            aliases[display.lower()] = canonical
    return aliases


def get_podcast_signal_terms() -> set[str]:
    """Return high-signal show names, host names, and tags used to distinguish genuine clips from spam."""
    terms: set[str] = set()
    for entry in FAMOUS_PODCASTS:
        name = str(entry.get("name") or "").strip().lower()
        if len(name) >= 4:
            terms.add(name)
        handle = str(entry.get("handle") or "").lstrip("@").strip().lower()
        if len(handle) >= 4:
            terms.add(handle)
        for tag in entry.get("tags") or []:
            norm = str(tag).strip().lower()
            if len(norm) >= 4:
                terms.add(norm)
    return terms


def get_discovery_defaults_for_channel(channel_slug: str) -> dict[str, list[str]]:
    """Return high-signal default podcast handles and trending niche hashtags for a channel slug."""
    slug = (channel_slug or "").strip().lower()
    if "byte" in slug or "tech" in slug or "ai" in slug:
        key = "bytecutsfm"
    else:
        key = "castcutsfm"
    watchlist = next((p["handles"] for p in WATCHLIST_PACKS if p["id"] == key), [])
    hashtags = list(TRENDING_NICHE_HASHTAGS.get(key, ()))
    return {
        "handles": list(watchlist),
        "hashtags": hashtags[:10],
    }


def get_discovery_library_payload(
    *,
    rust_core_active: bool = False,
    rust_core_mode: str = "python",
) -> dict[str, Any]:
    categories = sorted({item["category"] for item in FAMOUS_PODCASTS})
    return {
        "categories": categories,
        "podcast_categories": categories,
        "podcasts": FAMOUS_PODCASTS,
        "hashtag_packs": HASHTAG_PACKS,
        "watchlist_packs": WATCHLIST_PACKS,
        "trending_hashtags": {k: list(v) for k, v in TRENDING_NICHE_HASHTAGS.items()},
        "rust_core_active": rust_core_active,
        "rust_core_mode": rust_core_mode,
    }
