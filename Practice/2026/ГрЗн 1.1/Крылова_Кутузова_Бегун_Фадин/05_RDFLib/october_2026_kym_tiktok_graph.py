"""Build an RDFLib graph for the October 2026 KYM -> TikTok pilot.

The numeric metrics in this file are not Creative Center exports. They are
TikTok metrics explicitly reported inside the corresponding Know Your Meme
articles. The graph keeps the provenance and the missing Creative Center
status explicit so a later collection can extend it safely.
"""

from datetime import date
from pathlib import Path
import re

from rdflib import Graph, Literal, Namespace, URIRef
from rdflib.namespace import DC, RDF, RDFS, XSD


ROOT = Path(__file__).resolve().parent
OUT = ROOT / "october_2026_kym_tiktok.ttl"

KG = Namespace("https://example.org/tiktok-kg/")
PROV = Namespace("http://www.w3.org/ns/prov#")


PILOT_SOURCE = "https://knowyourmeme.com/editorials/poll/see-the-winner-of-october-2026s-meme-of-the-month"
CREATIVE_CENTER_URL = "https://ads.tiktok.com/creative/creativeCenter/trends/hashtag?countryCode=US&period=30&LanguageId=1"


TRENDS = [
    {
        "slug": "baby-you-buggin",
        "label": "Baby You Buggin'",
        "source": "https://knowyourmeme.com/memes/baby-you-buggin",
        "kym_year": 2026,
        "kym_type": "Song, Catchphrase",
        "status": "confirmed",
        "origin": "TikTok",
        "keys": ["#babyyoubuggin", "#babyyoubugging", "#buggin", "#kpop"],
        "people": [("claudiman98", "TikTok example"), ("abipandabi", "TikTok example"), (".ch1mmyy", "TikTok example")],
        "metrics": [
            ("2026-10-03", "views", 335000, "On October 3rd, TikToker @claudiman98 posted a POV meme ... garnering over 335,000 views in three days."),
            ("2026-10-04", "views", 1000000, "On October 4th, TikToker @abipandabi posted a video ... garnering over one million views in two days."),
            ("2026-10-05", "views", 384000, "On October 5th, TikToker @.ch1mmyy posted a meme ... garnering over 384,000 views in a day."),
        ],
    },
    {
        "slug": "code-rot-filter",
        "label": "Code Rot Filter / Yep It's Code Rotted Indeed",
        "source": "https://knowyourmeme.com/memes/code-rot-filter-yep-its-code-rotted-indeed",
        "kym_year": 2026,
        "kym_type": "Participatory Media, Viral Video",
        "status": "confirmed",
        "origin": "TikTok",
        "keys": ["#coderot", "#filter", "#meme", "#satire"],
        "people": [("ted.broome1", "TikTok example"), ("rip.wex", "TikTok example"), ("penutisthebestnickname", "TikTok example")],
        "metrics": [
            ("2026-10-16", "views", 1200000, "On October 16th, TikToker @ted.broome1 ... garnering over 1.2 million views in six days."),
            ("2026-10-18", "views", 183000, "On October 18th, TikToker @rip.wex ... garnering over 183,000 views in four days."),
            ("2026-10-19", "views", 915000, "On October 19th, TikToker @penutisthebestnickname ... garnering over 915,000 views in three days."),
        ],
    },
    {
        "slug": "losercore-playlist",
        "label": "Losercore Playlist",
        "source": "https://knowyourmeme.com/memes/losercore-playlist",
        "kym_year": 2026,
        "kym_type": "Participatory Media",
        "status": "submission",
        "origin": "Spotify / TikTok",
        "keys": ["#losercore", "#tvgirl", "#memoboy", "#wifiskeleton"],
        "sounds": ["Insomniac – Memo Boy"],
        "people": [("user406398991", "originating TikTok promoter"), ("tillybillybool", "TikTok spread example")],
        "metrics": [
            ("2026-10-05", "views", 700000, "On October 5th, @user406398991 posted an animation that gained over 700,000 views in three days."),
            ("2026-10-06", "views", 830000, "On October 6th, @user406398991 posted a video ... gaining over 830,000 views in two days."),
            ("2026-10-07", "views", 910000, "On October 7th, @user406398991 posted another video ... gaining over 910,000 views in a day."),
        ],
    },
    {
        "slug": "black-cat-clapping",
        "label": "Black Cat Clapping",
        "source": "https://knowyourmeme.com/memes/black-cat-clapping",
        "kym_year": 2026,
        "kym_type": "AI-generated, Viral Video",
        "status": "confirmed",
        "origin": "Instagram / TikTok",
        "keys": ["#clappingcatmeme", "#clappingcat", "#cat", "#viralvideo"],
        "people": [("mis2027seniors", "TikTok example"), ("yeltiktok", "TikTok example")],
        "metrics": [
            ("2026-10-01", "views", 1500000, "On October 1st, 2026, TikToker @yeltiktok posted a version ... gained over 1.5 million views in four days."),
        ],
    },
    {
        "slug": "iqmaxx-wojak-edits",
        "label": "IQmaxx Wojak Edits",
        "source": "https://knowyourmeme.com/memes/iqmaxx-wojak-edits",
        "kym_year": 2026,
        "kym_type": "Exploitable, Image Macro",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#iqmaxx", "#wojak", "#spinningapple", "#larp"],
        "people": [("udddmode", "TikTok example"), ("puredisgusting", "TikTok example")],
        "metrics": [
            ("2026-10-05", "views", 665000, "On October 5th, TikToker @udddmode ... garnering over 665,000 views in a day."),
        ],
    },
    {
        "slug": "tony-stark-head-turn",
        "label": "Tony Stark Head Turn / Iron Man Looking",
        "source": "https://knowyourmeme.com/memes/tony-stark-head-turn-iron-man-looking",
        "kym_year": 2026,
        "kym_type": "Reaction, Exploitable",
        "status": "confirmed",
        "origin": "TikTok",
        "keys": ["#tonystark", "#ironman", "#avengersendgame", "#marvel"],
        "people": [("baconrasherz", "TikTok example"), ("not3marr", "TikTok example"), ("mrrizzler.5", "TikTok example")],
        "notes": ["KYM describes the main TikTok spike as beginning in late September and continuing through October 2026."],
        "metrics": [
            ("2026-09-25", "views", 573700, "On September 25th, TikTok user @baconrasherz ... received over 573,700 views."),
            ("2026-09-25", "likes", 149300, "On September 25th, TikTok user @baconrasherz ... received over 149,300 likes."),
            ("2026-09-26", "views", 4300000, "On September 26th, TikTok user @not3marr ... received over 4.3 million views."),
            ("2026-09-26", "likes", 1000000, "On September 26th, TikTok user @not3marr ... received over 1 million likes."),
            ("2026-09-26", "views", 2000000, "The same day, @mrrizzler.5 ... received over 2 million views."),
            ("2026-09-26", "likes", 313100, "The same day, @mrrizzler.5 ... received over 313,100 likes."),
        ],
    },
    {
        "slug": "state-property-lock-em-up",
        "label": "Lock 'Em Up / State Property",
        "source": "https://knowyourmeme.com/memes/lock-em-up-state-property",
        "kym_year": 2025,
        "kym_type": "Catchphrase, Exploitable, Lip Dub, Viral Video",
        "status": "confirmed",
        "origin": "TikTok",
        "keys": ["#state", "#property", "#lockemup", "#treytaylor", "#crewetractor"],
        "people": [("bird28thegr8", "original TikTok uploader"), ("liljacq2funny", "October 2026 resurgence example")],
        "notes": ["This is an October 2026 resurgence of a 2025 meme, not a new 2026 origin."],
        "metrics": [
            ("2026-10-05", "views", 1100000, "On October 5th, 2026, TikToker @liljacq2funny ... gained over 1.1 million views in 10 days."),
        ],
    },
    {
        "slug": "biddy-blas-scrib-doon",
        "label": "Biddy Blas / Scrib Doon",
        "source": "https://knowyourmeme.com/memes/biddy-blas-scrib-doon",
        "kym_year": 2026,
        "kym_type": "Viral Video, Exploitable",
        "status": "submission",
        "origin": "TikTok / YouTube",
        "keys": ["#biddyblas", "#scribdoon", "#starwars", "#starwarsgalacticracer"],
        "people": [("herooffereldenirl", "TikTok example")],
        "metrics": [
            ("2026-10-09", "views", 64000, "On October 9th, TikToker @herooffereldenirl ... gaining over 64,000 views in three days."),
        ],
    },
    {
        "slug": "whats-up-brah",
        "label": "Randy Marsh vs. / What's Up Brah?",
        "source": "https://knowyourmeme.com/memes/randy-marsh-vs-whats-up-brah",
        "kym_year": 2026,
        "kym_type": "Exploitable",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#whatsupbrah", "#randymarsh", "#southpark", "#randymarshsouthpark"],
        "sounds": ["RandyMarsh vs…"],
        "people": [("clive.35", "TikTok example"), ("randy_m5", "TikTok example"), ("themarshtotuff", "TikTok sound/account")],
        "metrics": [
            ("2026-10-07", "views", 1200000, "On October 7th, TikToker @clive.35 ... garnering over 1.2 million views in five days."),
            ("2026-10-07", "views", 1100000, "On the same day, TikToker @randy_m5 ... garnering over 1.1 million views in five days."),
        ],
    },
    {
        "slug": "tra-la-la-spongebob",
        "label": "Tra La La SpongeBob",
        "source": "https://knowyourmeme.com/memes/tra-la-la-spongebob",
        "kym_year": 2026,
        "kym_type": "Animation Meme, Viral Video",
        "status": "submission",
        "origin": "TikTok / YouTube",
        "keys": ["#tralala", "#tralalaspongebob", "#spongebob", "#ethansclubhouse"],
        "people": [("eft702", "TikTok example"), ("pkpotato", "TikTok example"), ("uksus90", "TikTok redraw example")],
        "metrics": [
            ("2026-10-05", "views", 362100, "On October 5th, TikTok user @eft702 ... received over 362,100 views in about nine days."),
            ("2026-10-05", "likes", 80500, "On October 5th, TikTok user @eft702 ... received over 80,500 likes in about nine days."),
            ("2026-10-05", "views", 544100, "On October 5th, TikTok user @pkpotato ... received over 544,100 views in the same timeframe."),
            ("2026-10-05", "likes", 62100, "On October 5th, TikTok user @pkpotato ... received over 62,100 likes in the same timeframe."),
            ("2026-10-10", "views", 25000, "On October 10th, TikToker @uksus90 ... garnering over 25,000 views in five days."),
            ("2026-10-10", "likes", 1150, "On October 10th, TikToker @uksus90 ... garnering 1,150 likes in five days."),
        ],
    },
    {
        "slug": "ai-rumpelstiltskin",
        "label": "AI Rumpelstiltskin / Tip Toein' In My Jordans",
        "source": "https://knowyourmeme.com/memes/ai-rumpelstiltskin-tip-toein-in-my-jordans",
        "kym_year": 2026,
        "kym_type": "AI-generated, Exploitable",
        "status": "confirmed",
        "origin": "Instagram",
        "keys": ["#tiptoeinginmyjordans", "#rumplestiltskin", "#jordans", "#ai"],
        "sounds": ["Tip Toe Wing In My Jawwwdinz – RiFF RAFF"],
        "people": [("6aimbot9", "TikTok lead-in example"), ("ns7films", "TikTok example")],
        "notes": ["KYM documents TikTok spread through October; the cited TikTok view count is a September 29 lead-in observation."],
        "metrics": [
            ("2026-09-29", "views", 850000, "On September 29th, TikToker @6aimbot9 posted a meme ... gaining over 850,000 views in a week."),
        ],
    },
    {
        "slug": "hypergamy-chart",
        "label": "Hypergamy Chart",
        "source": "https://knowyourmeme.com/memes/hypergamy-chart",
        "kym_year": 2018,
        "kym_type": "Exploitable, Participatory Media",
        "status": "submission",
        "origin": "Reddit",
        "keys": ["#hypergamy", "#hypergammy", "#looksmaxxing", "#dating"],
        "people": [("lightskin.gio", "October 2026 TikTok example"), ("visserpill", "TikTok example")],
        "notes": ["An older meme with a documented TikTok revival in 2026."],
        "metrics": [
            ("2026-10-14", "views", 2000000, "On October 14th, 2026, TikToker @lightskin.gio ... garnering over 2 million views in five days."),
        ],
    },
    {
        "slug": "while-they-are-out-partying",
        "label": "While They Are Out Partying",
        "source": "https://knowyourmeme.com/memes/while-they-are-out-partying",
        "kym_year": 2025,
        "kym_type": "Catchphrase, Participatory Media",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#outpartyingbtw", "#roblox", "#soccer", "#funny"],
        "people": [("aleexera", "October 2026 TikTok example"), ("ryu_da_sigma", "October 2026 TikTok example")],
        "notes": ["KYM records further popularization on TikTok between August and October 2026."],
        "metrics": [
            ("2026-10-13", "views", 8500000, "On October 13th, 2026, TikToker @aleexera ... garnering over 8.5 million views in a week."),
            ("2026-10-18", "views", 35000000, "On October 18th, TikToker @ryu_da_sigma ... garnering over 35 million views in three days."),
        ],
    },
    {
        "slug": "im-so-sorry-tiktok-trend",
        "label": "I'm So Sorry TikTok Trend",
        "source": "https://knowyourmeme.com/memes/im-so-sorry-tiktok-trend",
        "kym_year": 2026,
        "kym_type": "Participatory Media",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#imsosorry", "#ilied", "#halloween", "#halloweencostume"],
        "sounds": ["original sound – secret"],
        "people": [("girllover4u1", "October 2026 TikTok example"), ("ciaraamandaa", "October 2026 TikTok example")],
        "metrics": [
            ("2026-10-20", "views", 2100000, "On October 20th, TikToker @girllover4u1 ... garnering over 2.1 million views in two days."),
            ("2026-10-21", "views", 2900000, "On October 21st, TikToker @ciaraamandaa ... garnering over 2.9 million views in a day."),
        ],
    },
    {
        "slug": "then-i-walk-in",
        "label": "Then I Walk In",
        "source": "https://knowyourmeme.com/memes/then-i-walk-in",
        "kym_year": 2026,
        "kym_type": "Catchphrase, Character, Exploitable, Participatory Media",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#theniwalkin", "#alexanderthegreat025", "#looksmaxxing", "#cringe"],
        "people": [("5x5×5l", "October 2026 TikTok example"), ("290dan", "October 2026 TikTok example"), ("alexanderthegreat025", "central person and TikTok example"), ("georgegaraway", "October 2026 TikTok example")],
        "metrics": [
            ("2026-10-08", "views", 115000, "On October 8th, 2026, TikToker @5x5×5l ... gaining over 115,000 views in three weeks."),
            ("2026-10-22", "views", 2000000, "On October 22nd, TikToker @290dan ... gained over 2 million views in five days."),
            ("2026-10-22", "views", 2400000, "That day, @alexanderthegreat025 ... garnering over 2.4 million views in five days."),
            ("2026-10-24", "views", 3000000, "On October 24th, 2026, TikToker @georgegaraway ... garnering over 3 million views in three days."),
        ],
    },
    {
        "slug": "skull-cap-trend",
        "label": "Skull Cap Trend",
        "source": "https://knowyourmeme.com/memes/skull-cap-trend",
        "kym_year": 2026,
        "kym_type": "Participatory Media",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#skullcap", "#trend", "#viral", "#satire"],
        "sounds": ["original sound – SoulReligion", "original sound – Eman"],
        "people": [("big_bobby6929", "October 2026 TikTok example"), ("antoniopieterss", "October 2026 TikTok example"), ("grumpyleanneandmaitland", "October 2026 TikTok example"), ("_mc_chicken_lover", "October 2026 TikTok example"), ("brodyjboling", "October 2026 TikTok example")],
        "metrics": [
            ("2026-10-16", "views", 7400000, "On October 16th, 2026, TikTok user @big_bobby6929 ... received over 7.4 million views in 11 days."),
            ("2026-10-16", "likes", 286400, "On October 16th, 2026, TikTok user @big_bobby6929 ... received 286,400 likes in 11 days."),
            ("2026-10-18", "views", 12800000, "On October 18th, 2026, TikTok user @antoniopieterss ... received over 12.8 million views in nine days."),
            ("2026-10-18", "likes", 2300000, "On October 18th, 2026, TikTok user @antoniopieterss ... received 2.3 million likes in nine days."),
            ("2026-10-21", "views", 11300000, "On October 21st, 2026, TikTok user @_mc_chicken_lover ... received over 11.3 million views in six days."),
            ("2026-10-21", "likes", 2800000, "On October 21st, 2026, TikTok user @_mc_chicken_lover ... received 2.8 million likes in six days."),
            ("2026-10-23", "views", 9300000, "On October 23rd, 2026, TikTok user @brodyjboling ... received over 9.3 million views in four days."),
            ("2026-10-23", "likes", 1500000, "On October 23rd, 2026, TikTok user @brodyjboling ... received 1.5 million likes in four days."),
        ],
    },
    {
        "slug": "yohohoho-binkusuno-sake",
        "label": "Yohohoho / Binkusuno Sake by Ado",
        "source": "https://knowyourmeme.com/memes/yohohoho-binkusuno-sake-by-ado",
        "kym_year": 2022,
        "kym_type": "Remix, Song",
        "status": "submission",
        "origin": "One Piece Film: Red",
        "keys": ["#yohohoho", "#onepiece", "#miniproducer", "#funny"],
        "sounds": ["perc a trick – Aclo"],
        "people": [("polis2x", "October 2026 TikTok example"), ("ohjaliyah", "October 2026 TikTok example"), ("sanilovesmusic", "October 2026 TikTok example")],
        "notes": ["KYM reports that the source remix had more than 57,000 TikTok uses during October 2026."],
        "metrics": [
            ("2026-10-08", "views", 7300000, "On October 8th, 2026, TikToker @polis2x ... gained over 7.3 million views in two weeks."),
            ("2026-10-13", "views", 10400000, "On October 13th, TikToker @ohjaliyah ... garnering over 10.4 million views in a week."),
            ("2026-10-15", "views", 2500000, "On October 15th, 2026, TikTok user @sanilovesmusic ... garnering over 2.5 million views in a week."),
            ("2026-10-31", "soundUses", 57000, "The original sound for @prod_aclo's remix went viral throughout October 2026, inspiring over 57,000 uses."),
        ],
    },
    {
        "slug": "boo-trend",
        "label": "Boo Trend",
        "source": "https://knowyourmeme.com/memes/boo-trend",
        "kym_year": 2026,
        "kym_type": "Participatory Media",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#boo", "#booo", "#prank", "#funny"],
        "people": [("jayciebelcher3", "October 2026 TikTok example"), ("93930.r", "October 2026 TikTok example"), ("kkk4t33", "October 2026 TikTok example"), ("nimrashamid", "October 2026 TikTok example"), ("lily_d.88", "October 2026 TikTok example")],
        "metrics": [
            ("2026-10-02", "views", 1000000, "On October 2nd, 2026, TikTok user @jayciebelcher3 ... received over 1 million views in approximately 11 days."),
            ("2026-10-02", "likes", 241200, "On October 2nd, 2026, TikTok user @jayciebelcher3 ... received 241,200 likes."),
            ("2026-10-03", "views", 1700000, "On October 3rd, 2026, TikTok user @93930.r ... received over 1.7 million views in about 10 days."),
            ("2026-10-03", "likes", 308000, "On October 3rd, 2026, TikTok user @93930.r ... received 308,000 likes."),
            ("2026-10-06", "views", 2600000, "On October 6th, 2026, TikTok user @kkk4t33 ... received over 2.6 million views in roughly one week."),
            ("2026-10-06", "likes", 641300, "On October 6th, 2026, TikTok user @kkk4t33 ... received 641,300 likes."),
            ("2026-10-09", "views", 735300, "On October 9th, 2026, TikTok user @nimrashamid ... received over 735,300 views in approximately four days."),
            ("2026-10-09", "likes", 145900, "On October 9th, 2026, TikTok user @nimrashamid ... received 145,900 likes."),
            ("2026-10-12", "views", 1300000, "On October 12th, 2026, TikTok user @lily_d.88 ... received over 1.3 million views in about one day."),
            ("2026-10-12", "likes", 334700, "On October 12th, 2026, TikTok user @lily_d.88 ... received 334,700 likes."),
        ],
    },
    {
        "slug": "tom-holland-staring",
        "label": "Tom Holland Staring / Face Meme",
        "source": "https://knowyourmeme.com/memes/tom-holland-staring-face-meme",
        "kym_year": 2026,
        "kym_type": "Exploitable, Image Macro",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#tomholland", "#gtavi", "#tomhollandmeme", "#meme"],
        "people": [("el.cobbler", "October 2026 TikTok example"), ("tung_tung_675", "October 2026 TikTok example"), ("makzw0", "October 2026 TikTok example")],
        "metrics": [
            ("2026-10-05", "views", 240000, "On October 5th, 2026, TikToker @el.cobbler ... gaining over 240,000 views in three weeks."),
            ("2026-10-15", "views", 1700000, "On October 15th, 2026, TikToker @tung_tung_675 ... garnering over 1.7 million views in 10 days."),
            ("2026-10-18", "views", 395000, "On October 18th, TikToker @makzw0 ... garnering over 395,000 views in a week."),
        ],
    },
    {
        "slug": "thank-you-baby",
        "label": "Thank You Baby / Thank You Babeh",
        "source": "https://knowyourmeme.com/memes/thank-you-baby-thank-you-babeh",
        "kym_year": 2026,
        "kym_type": "Participatory Media, Song, Viral Video",
        "status": "submission",
        "origin": "TikTok",
        "keys": ["#thankyoubaby", "#thankyoubabeh", "#5050twin", "#5050twins"],
        "sounds": ["original sound – drebabygums", "Thank You Babeh – THE 5050 TWINS"],
        "people": [("fiftyfifty082", "central TikTok creators"), ("brooklynp_31", "October 2026 TikTok example"), ("80ktwins", "October 2026 TikTok example"), ("familyflawsandall", "October 2026 TikTok example")],
        "notes": ["KYM reports 240,000 TikTok videos using the primary sound by October 20, 2026."],
        "metrics": [
            ("2026-10-07", "likes", 150700, "On October 7th, 2026, TikToker @brooklynp_31 ... receiving over 150,700 likes in two weeks."),
            ("2026-10-12", "views", 1300000, "On October 12th, the fiftyfifty082 TikTok account ... garnered over 1.3 million views in one week."),
            ("2026-10-14", "likes", 298500, "On October 14th, 2026, TikTokers Kiyel and Kamar (80ktwins) ... received over 298,500 likes in six days."),
            ("2026-10-14", "likes", 56200, "On October 14th, TikTok user @familyflawsandall ... garnering over 56,200 likes in six days."),
            ("2026-10-20", "soundUses", 240000, "By October 20th, 2026, the original sound uploaded by @drebabygums had accumulated over 240,000 videos using the song."),
        ],
    },
]


def slugify(value: str) -> str:
    return value.lower().replace(" ", "-").replace("'", "").replace("/", "-")


def add_literal(g: Graph, subject: URIRef, predicate: URIRef, value, datatype=None):
    if datatype:
        g.add((subject, predicate, Literal(value, datatype=datatype)))
    else:
        g.add((subject, predicate, Literal(value)))


def build_graph() -> Graph:
    g = Graph()
    for prefix, namespace in {
        "kg": KG,
        "prov": PROV,
        "dc": DC,
        "rdfs": RDFS,
        "xsd": XSD,
    }.items():
        g.bind(prefix, namespace)

    for cls in ["Trend", "Person", "Hashtag", "Sound", "MetricObservation", "Source", "VideoExample", "Evidence"]:
        g.add((KG[cls], RDF.type, RDFS.Class))

    source = KG["source/kym-october-2026-poll"]
    g.add((source, RDF.type, KG.Source))
    add_literal(g, source, RDFS.label, "KYM October 2026 Meme of the Month article")
    add_literal(g, source, KG.sourceUrl, PILOT_SOURCE)
    add_literal(g, source, KG.sourceType, "Know Your Meme editorial")
    add_literal(g, source, KG.accessedAt, "2026-11-04", XSD.date)

    cc = KG["source/tiktok-creative-center"]
    g.add((cc, RDF.type, KG.Source))
    add_literal(g, cc, RDFS.label, "TikTok Creative Center")
    add_literal(g, cc, KG.sourceUrl, CREATIVE_CENTER_URL)
    add_literal(g, cc, KG.collectionStatus, "not_collected")
    add_literal(g, cc, KG.collectionNote, "The Creative Center page did not return usable metric rows in this run.")

    for item in TRENDS:
        trend = KG[f"trend/{item['slug']}"]
        article_source = KG[f"source/kym-{item['slug']}"]
        g.add((article_source, RDF.type, KG.Source))
        add_literal(g, article_source, RDFS.label, f"Know Your Meme: {item['label']}")
        add_literal(g, article_source, KG.sourceUrl, item["source"])
        add_literal(g, article_source, KG.sourceType, "Know Your Meme encyclopedia entry")
        add_literal(g, article_source, KG.accessedAt, "2026-11-04", XSD.date)
        g.add((article_source, KG.documentsTrend, trend))
        g.add((trend, RDF.type, KG.Trend))
        add_literal(g, trend, RDFS.label, item["label"])
        add_literal(g, trend, KG.kymUrl, item["source"])
        add_literal(g, trend, KG.kymYear, item["kym_year"], XSD.integer)
        add_literal(g, trend, KG.kymType, item["kym_type"])
        add_literal(g, trend, KG.kymStatus, item["status"])
        add_literal(g, trend, KG.originPlatform, item["origin"])
        add_literal(g, trend, KG.collectionScope, "October 2026 pilot")
        add_literal(g, trend, KG.creativeCenterCollectionStatus, "not_collected")
        g.add((trend, KG.kymSource, URIRef(item["source"])))
        g.add((trend, KG.hasSourceRecord, article_source))

        for note in item.get("notes", []):
            add_literal(g, trend, KG.dataNote, note)

        for key in item.get("keys", []):
            key_id = slugify(key.lstrip("#"))
            key_node = KG[f"hashtag/{key_id}"]
            g.add((key_node, RDF.type, KG.Hashtag))
            add_literal(g, key_node, RDFS.label, key)
            g.add((trend, KG.hasCandidateHashtag, key_node))

        for sound in item.get("sounds", []):
            sound_node = KG[f"sound/{slugify(sound)}"]
            g.add((sound_node, RDF.type, KG.Sound))
            add_literal(g, sound_node, RDFS.label, sound)
            g.add((trend, KG.hasCandidateSound, sound_node))

        for handle, role in item.get("people", []):
            person_node = KG[f"person/{slugify(handle.lstrip('@'))}"]
            g.add((person_node, RDF.type, KG.Person))
            add_literal(g, person_node, KG.accountHandle, f"@{handle}")
            add_literal(g, person_node, KG.roleInEvidence, role)
            g.add((person_node, KG.participantIn, trend))

        for index, (observed, metric, value, evidence) in enumerate(item["metrics"], start=1):
            observation = KG[f"observation/{item['slug']}-{observed}-{metric}-{index}"]
            evidence_node = KG[f"evidence/{item['slug']}-{observed}-{metric}-{index}"]
            g.add((observation, RDF.type, KG.MetricObservation))
            g.add((observation, KG.observationForTrend, trend))
            g.add((observation, KG.sourceDocument, URIRef(item["source"])))
            g.add((observation, PROV.wasDerivedFrom, URIRef(item["source"])))
            add_literal(g, observation, KG.observedAt, observed, XSD.date)
            add_literal(g, observation, KG.metricType, metric)
            operator = "greaterThan" if re.search(r"\b(over|more than)\b", evidence, flags=re.I) else "exact"
            add_literal(g, observation, KG.metricOperator, operator)
            add_literal(g, observation, KG.metricValue, value, XSD.integer)
            if operator == "greaterThan":
                add_literal(g, observation, KG.metricValueLowerBound, value, XSD.integer)
            add_literal(g, observation, KG.metricUnit, metric)
            add_literal(g, observation, KG.evidenceText, evidence)
            add_literal(g, observation, KG.metricSourceType, "KYM-reported TikTok example")
            g.add((observation, KG.supportedBy, evidence_node))

            g.add((evidence_node, RDF.type, KG.Evidence))
            g.add((evidence_node, KG.evidenceSource, article_source))
            g.add((evidence_node, KG.supportsObservation, observation))
            add_literal(g, evidence_node, KG.extractionMethod, "manual extraction from public KYM article")
            add_literal(g, evidence_node, KG.extractedAt, "2026-11-04", XSD.date)
            add_literal(g, evidence_node, KG.quotedText, evidence)

            if metric != "soundUses":
                handle_match = re.search(r"@([\w.×]+)", evidence)
                if handle_match:
                    handle = handle_match.group(1)
                    person_node = KG[f"person/{slugify(handle)}"]
                    video_node = KG[f"video-example/{item['slug']}-{observed}-{index}"]
                    g.add((person_node, RDF.type, KG.Person))
                    add_literal(g, person_node, KG.accountHandle, f"@{handle}")
                    g.add((video_node, RDF.type, KG.VideoExample))
                    add_literal(g, video_node, RDFS.label, f"KYM-cited TikTok example for {item['label']}")
                    add_literal(g, video_node, KG.platform, "TikTok")
                    add_literal(g, video_node, KG.publishedAt, observed, XSD.date)
                    g.add((video_node, KG.videoMentionsTrend, trend))
                    g.add((video_node, KG.videoCreatedBy, person_node))
                    g.add((video_node, KG.sourceDocument, URIRef(item["source"])))
                    g.add((video_node, KG.hasMetricObservation, observation))

    return g


if __name__ == "__main__":
    graph = build_graph()
    graph.serialize(destination=OUT, format="turtle")
    print(f"Wrote {OUT}")
    print(f"Triples: {len(graph)}")
    print(f"Trends: {len(list(graph.subjects(RDF.type, KG.Trend)))}")
    print(f"Metric observations: {len(list(graph.subjects(RDF.type, KG.MetricObservation)))}")
    print(f"People: {len(list(graph.subjects(RDF.type, KG.Person)))}")
    print(f"Hashtags: {len(list(graph.subjects(RDF.type, KG.Hashtag)))}")
    print(f"Sounds: {len(list(graph.subjects(RDF.type, KG.Sound)))}")
