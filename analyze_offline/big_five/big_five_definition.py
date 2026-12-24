OPENNESS = "openness"
CONSCIENTIOUSNESS = "conscientiousness"
EXTRAVERSION = "extraversion"
AGREEABLENESS = "agreeableness"
NEUROTICISM = "neuroticism"

DIMENSIONS = [
    OPENNESS,
    CONSCIENTIOUSNESS,
    EXTRAVERSION,
    AGREEABLENESS,
    NEUROTICISM,
]

FACETS = {
    OPENNESS: ["curiosity", "aesthetic sensitivity", "imagination"],
    CONSCIENTIOUSNESS: ["orderliness", "efficiency", "responsibility"],
    EXTRAVERSION: ["sociability", "assertiveness", "energy level"],
    AGREEABLENESS: ["compassion", "humility", "trust"],
    NEUROTICISM: ["anxiety", "depression", "emotional volatility"],
}

OPENNESS_DEFINITION = """Openness is measured by three facets: curiosity, aesthetic sensitivity, and imagination.
People high in openness typically show the following traits:
1. Curiosity
- Interested in a wide range of different things
- Has deep and thoughtful ideas
2. Aesthetic sensitivity
- Fascinated by art, music, or literature
- Values art and aesthetics
3. Imagination
- Creative and finds clever ways to get things done
- Has original ideas and comes up with new points
People low in openness typically show the following traits:
1. Curiosity
- Dislikes intellectual or philosophical discussions
- Has little interest in abstract concepts and ideas
2. Aesthetic sensitivity
- Not interested in art
- Finds poetry and plays boring
3. Imagination
- Barely creative
- Lacks imagination
"""

CONSCIENTIOUSNESS_DEFINITION = """Conscientiousness is measured by three facets: orderliness, efficiency, and responsibility.
People high in conscientiousness typically show the following traits:
1. Orderliness
- Plans things out and stays organized
- Keeps things neat and orderly
2. Efficiency
- Works efficiently and finishes what starts
- Persistent and sees tasks through to the end
3. Responsibility
- Dependable and reliable
- Can always be trusted by others
People low in conscientiousness typically show the following traits:
1. Orderliness
- Disorganized and untidy
- Does not like to clean up
2. Efficiency
- Rather lazy
- Has trouble starting to get a task done
3. Responsibility
- Sometimes lacks a sense of responsibility
- Sometimes acts irresponsibly
"""

EXTRAVERSION_DEFINITION = """Extraversion is measured by three facets: sociability, assertiveness, and energy level.
People high in extraversion typically show the following traits:
1. Sociability
- Outgoing and enjoys socializing
- Talkative and speaks readily
2. Assertiveness
- Firm and confident, willing to express opinions
- Often takes a leading role, like a leader
3. Energy level
- Energetic and full of vitality
- Full of enthusiasm
People low in extraversion typically show the following traits:
1. Sociability
- Rather quiet
- Sometimes shy and more introverted
2. Assertiveness
- Feels it is hard to influence others
- Prefers others to take the lead
3. Energy level
- Rarely feels excited or strongly motivated to do something
- Less energetic than others
"""

AGREEABLENESS_DEFINITION = """Agreeableness is measured by three facets: compassion, humility, and trust.
People high in agreeableness typically show the following traits:
1. Compassion
- Soft-hearted and sympathetic
- Helpful and selfless toward others
2. Humility
- Modest and respectful toward others
- Courteous and deferential
3. Trust
- Generous and forgiving
- Prefers to assume the best about people
People low in agreeableness typically show the following traits:
1. Compassion
- Has little sympathy for others
- Sometimes cold and indifferent
2. Humility
- Often disagrees with others
- Sometimes rude to people
3. Trust
- Often finds fault with others
- Distrusts others and questions their intentions
"""

NEUROTICISM_DEFINITION = """Neuroticism is measured by three facets: anxiety, depression, and emotional volatility.
People high in neuroticism typically show the following traits:
1. Anxiety
- Easily tense
- Often worried and anxious about many things
2. Depression
- Often feels sad
- Often feels gloomy and down
3. Emotional volatility
- Mood swings and frequent emotional ups and downs
- Emotionally changeable and prone to anger
People low in neuroticism typically show the following traits:
1. Anxiety
- Calm and good at handling pressure
- Rarely feels anxious or afraid
2. Depression
- Stays positive after setbacks
- Feels secure and satisfied with oneself
3. Emotional volatility
- Emotionally stable and slow to anger
- Able to control one's emotions
"""

DEFINITION = {
    OPENNESS: OPENNESS_DEFINITION,
    CONSCIENTIOUSNESS: CONSCIENTIOUSNESS_DEFINITION,
    EXTRAVERSION: EXTRAVERSION_DEFINITION,
    AGREEABLENESS: AGREEABLENESS_DEFINITION,
    NEUROTICISM: NEUROTICISM_DEFINITION,
}

LEVELS = ["high", "low", "uncertain"]
