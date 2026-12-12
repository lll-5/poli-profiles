import os

BASE_DIR = os.path.dirname(os.path.abspath(__file__))
DATA_DIR = os.path.join(BASE_DIR, "data")
WIKI_DIR = os.path.join(DATA_DIR, "wiki_raw")
NEWS_DIR = os.path.join(DATA_DIR, "news")
DYN_DIR = os.path.join(DATA_DIR, "dynamic")
PROFILE_DIR = os.environ.get("PROFILE_DIR") or os.path.join(DATA_DIR, "profiles")
LOG_DIR = os.path.join(BASE_DIR, "logs")

PROXY = os.environ.get("WIKI_PROXY", "http://127.0.0.1:7891")
WIKI_HOSTS = {"zh": "zh." + "wikip" + "edia.org", "en": "en." + "wikip" + "edia.org"}
UA = "PoliProfilesBot/1.0 (academic research; https://github.com/lll-5/poli-profiles)"

LLM_BASE = os.environ.get("LLM_BASE", "http://127.0.0.1:11441/v1")
LLM_MODEL = os.environ.get("LLM_MODEL", "deepseek-v4-flash")
LLM_TIMEOUT = int(os.environ.get("LLM_TIMEOUT", "900"))

NEWS_REPO = "hellowydwyd/Military-sitrep-kg"
NEWS_CLONE = os.path.join(NEWS_DIR, NEWS_REPO.split("/")[1])

STATIC_FIELDS = ["name", "aliases", "gender", "birth_date", "native_place",
                 "birth_place", "nationality", "ethnicity", "religion"]
SEMI_FIELDS = ["identity_occupation", "education_experiences", "social_relations", "occupation_experiences",
               "awards_works", "ideology"]
DYNAMIC_FIELDS = ["public_evaluations", "major_events",
                  "main_viewpoints", "recent_activities", "public_schedules"]

FIELD_ORDER = ["name", "aliases", "gender", "birth_date", "native_place", "birth_place",
               "nationality", "ethnicity", "religion", "identity_occupation",
               "public_evaluations", "major_events", "social_relations", "main_viewpoints",
               "occupation_experiences", "education_experiences", "recent_activities",
               "public_schedules", "awards_works", "ideology"]

PEOPLE = {
    "putin": {"zh": "弗拉基米尔·普京", "en": "Vladimir Putin", "role": "俄罗斯总统",
              "aliases": ["普京", "Putin", "Vladimir Putin", "弗拉基米尔·普京"]},
    "trump": {"zh": "唐纳德·特朗普", "en": "Donald Trump", "role": "美国总统",
              "aliases": ["特朗普", "Trump", "Donald Trump"]},
    "Xi_Jinping": {"zh": "习近平", "en": "Xi Jinping", "role": "中国国家主席、中央军委主席",
                   "aliases": ["习近平", "Xi Jinping"]},
    "prabowo": {"zh": "普拉博沃·苏比安托", "en": "Prabowo Subianto",
                "aliases": ["普拉博沃", "Prabowo"]},
    "sheinbaum": {"zh": "克劳迪娅·辛鲍姆", "en": "Claudia Sheinbaum",
                  "aliases": ["辛鲍姆", "Sheinbaum"]},
    "takaichi_sanae": {"zh": "高市早苗", "en": "Sanae Takaichi",
                       "aliases": ["高市早苗", "Takaichi", "Sanae Takaichi"]},
    "lee_jae_myung": {"zh": "李在明", "en": "Lee Jae-myung",
                      "aliases": ["李在明", "Lee Jae-myung", "Lee Jae Myung"]},
    "albanese": {"zh": "安东尼·阿尔巴尼斯", "en": "Anthony Albanese",
                 "aliases": ["阿尔巴尼斯", "Albanese"]},
    "anwar_ibrahim": {"zh": "安瓦尔·易卜拉欣", "en": "Anwar Ibrahim",
                      "aliases": ["安瓦尔", "Anwar Ibrahim"]},
    "bolkiah": {"zh": "哈桑纳尔·博尔基亚", "en": "Hassanal Bolkiah",
                "aliases": ["博尔基亚", "Bolkiah", "Hassanal Bolkiah"]},
    "carney": {"zh": "马克·卡尼", "en": "Mark Carney",
               "aliases": ["马克·卡尼", "Mark Carney"]},
    "marape": {"zh": "詹姆斯·马拉佩", "en": "James Marape",
               "aliases": ["马拉佩", "Marape"]},
    "to_lam": {"zh": "苏林", "en": "Tô Lâm",
               "aliases": ["苏林", "Tô Lâm", "To Lam"]},
    "fujimori": {"zh": "藤森庆子", "en": "Keiko Fujimori",
                 "aliases": ["藤森庆子", "Keiko Fujimori"]},
    "boric": {"zh": "加夫列尔·博里奇", "en": "Gabriel Boric",
              "aliases": ["博里奇", "Boric"]},
    "anutin": {"zh": "阿努廷·参威拉恭", "en": "Anutin Charnvirakul",
               "aliases": ["阿努廷", "Anutin"]},
    "john_lee": {"zh": "李家超", "en": "John Lee Ka-chiu",
                 "aliases": ["李家超", "John Lee"]},
    "zelenskyy": {"zh": "弗拉基米尔·泽连斯基", "en": "Volodymyr Zelenskyy", "role": "乌克兰总统",
                  "aliases": ["泽连斯基", "泽伦斯基", "Zelenskyy", "Zelensky", "Volodymyr Zelenskyy"]},
    "netanyahu": {"zh": "本雅明·内塔尼亚胡", "en": "Benjamin Netanyahu", "role": "以色列总理",
                  "aliases": ["内塔尼亚胡", "纳坦雅胡", "Netanyahu", "Benjamin Netanyahu", "Bibi"]},
    "hegseth": {"zh": "皮特·赫格塞斯", "en": "Pete Hegseth", "role": "美国国防部长",
                "aliases": ["赫格塞斯", "赫格塞思", "Hegseth", "Pete Hegseth"]},
    "mojtaba_khamenei": {"zh": "穆杰塔巴·哈梅内伊", "en": "Mojtaba Khamenei", "role": "伊朗最高领袖",
                         "aliases": ["穆杰塔巴", "穆杰塔巴·哈梅内伊", "Mojtaba Khamenei", "Mojtaba"]},
    "cooper": {"zh": "布拉德·库珀", "en": "Brad Cooper", "role": "美国中央司令部司令",
               "wiki_en": "Brad Cooper (admiral)", "wiki_zh": "-",
               "aliases": ["布拉德·库珀", "库珀", "Brad Cooper"]},
    "zamir": {"zh": "埃亚尔·扎米尔", "en": "Eyal Zamir", "role": "以色列国防军总参谋长",
              "wiki_zh": "-",
              "aliases": ["埃亚尔·扎米尔", "扎米尔", "Eyal Zamir", "Zamir"]},
    "israel_katz": {"zh": "伊斯雷尔·卡茨", "en": "Israel Katz", "role": "以色列国防部长",
                    "aliases": ["伊斯雷尔·卡茨", "以色列·卡茨", "卡茨", "Israel Katz"]},
    "caine": {"zh": "丹·凯恩", "en": "Dan Caine", "role": "美国参谋长联席会议主席",
              "aliases": ["丹·凯恩", "丹凯恩", "凯恩", "Dan Caine", "Gen. Caine", "General Caine"]},
}
