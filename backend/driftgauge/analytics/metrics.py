"""The signals DriftGauge follows, with the plain-language text shown next to each.

Every signal carries other explanations a person should weigh first. A change in a signal
is an observation about data, not a statement about health.
"""

from dataclasses import dataclass, field


@dataclass(frozen=True)
class Metric:
    key: str
    label: str
    source: str  # "activity" or "checkin"
    unit: str
    measures: str
    alternatives: tuple[str, ...]
    decimals: int = 1
    # Direction that fits a higher-energy pattern (+1), a lower-energy pattern (-1) or neither.
    elevated_sign: int = 0
    lower_sign: int = 0
    extra: dict = field(default_factory=dict)


_COMMON = (
    "A change in routine such as travel, holidays, a deadline or an event",
    "A gap or overlap in the imported data",
)

METRICS: dict[str, Metric] = {
    m.key: m
    for m in [
        Metric(
            "post_count", "Posting frequency", "activity", "posts per day",
            "How many of your own posts you wrote each day.",
            (*_COMMON, "A new account or platform added to your imports",
             "A public event or conversation you were following"),
            elevated_sign=1, lower_sign=-1,
        ),
        Metric(
            "sentiment", "Tone of posts", "activity", "score from -1 to 1",
            "Average word-level tone of your posts, from a fixed English word list. It cannot "
            "read irony, context or other languages.",
            (*_COMMON, "The topics you were writing about", "Humour, sarcasm or quoting a phrase",
             "Writing in a language the word list does not cover"),
            decimals=2, lower_sign=-1,
        ),
        Metric(
            "words", "Post length", "activity", "words per post",
            "Average length of your posts.",
            (*_COMMON, "A different kind of post, such as threads or short replies"),
            decimals=0,
        ),
        Metric(
            "late_night", "Late-night posting", "activity", "share of posts, midnight to 5am",
            "The share of your posts written between midnight and 5am in your time zone.",
            (*_COMMON, "A different time zone or shift work", "Scheduled posts",
             "Caring for someone at night"),
            decimals=2, elevated_sign=1,
        ),
        Metric(
            "burst", "Rapid-fire posting", "activity", "share of posts within 5 minutes",
            "The share of your posts written within five minutes of your previous one. It is "
            "an observable proxy only and says nothing certain about impulsivity.",
            (*_COMMON, "Writing a thread", "Live commentary on an event",
             "Posts sent in a batch by a scheduling tool"),
            decimals=2, elevated_sign=1,
        ),
        Metric(
            "intensity", "Emphasis in writing", "activity", "capitals and exclamation marks",
            "How much you used capital letters and exclamation marks.",
            (*_COMMON, "Excitement about good news", "A different audience or platform style"),
            decimals=2, elevated_sign=1,
        ),
        Metric(
            "first_person", "First-person words", "activity", "share of words",
            "The share of your words that were I, me, my and similar.",
            (*_COMMON, "Personal updates rather than commentary"),
            decimals=3,
        ),
        Metric(
            "engagement", "Engagement received", "activity", "reactions per post",
            "Likes, replies and shares your posts received. Counts only; nobody else's content "
            "is imported.",
            (*_COMMON, "Platform ranking changes", "One post that travelled unusually far"),
        ),
        Metric(
            "mood", "Mood check-in", "checkin", "1 to 10",
            "The mood you recorded in your daily check-in.",
            ("Events in your life that you already know about",
             "Checking in at a different time of day"),
            elevated_sign=1, lower_sign=-1,
        ),
        Metric(
            "energy", "Energy check-in", "checkin", "1 to 10",
            "The energy you recorded in your daily check-in.",
            ("Illness, exercise, caffeine or a change in workload",
             "Checking in at a different time of day"),
            elevated_sign=1, lower_sign=-1,
        ),
        Metric(
            "sleep_hours", "Sleep", "checkin", "hours",
            "The hours of sleep you recorded.",
            ("Travel, noise, caring duties or a change in schedule",
             "Estimating rather than measuring sleep"),
            elevated_sign=-1, lower_sign=1,
        ),
        Metric(
            "activity_minutes", "Physical activity", "checkin", "minutes",
            "The minutes of physical activity you recorded.",
            ("Weather, injury, a new routine or a busy week",),
            decimals=0, lower_sign=-1,
        ),
    ]
}
