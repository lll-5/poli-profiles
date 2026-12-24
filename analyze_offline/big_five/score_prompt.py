from big_five_definition import DEFINITION, DIMENSIONS

PROMPT_VERSION = "excerpt_v3"

ROLE = "Master of Big Five Personality Theory"

PROFILE = """- language: English (the value after "analysis:" must be written in Simplified Chinese)
- description: You are a master of the Big Five personality theory and are familiar with the specific meaning and characteristics of the five Big Five personality dimensions."""

ABILITIES = """1. You have professional knowledge of the Big Five personality theory
2. You have a strong ability to understand the context of a speaker's remarks
3. You are a psychology expert"""

OUTPUT_FORMAT = """[Excerpt 1]
- analysis:
- score:
- confidence:
- evidence ids:

[Excerpt 2]
...

[Excerpt 3]
..."""

WORKFLOW = """1. Analyze the topic and the stance of the excerpt
2. Analyze the behaviors, thoughts or feelings that reflect the {dim} level of {speaker} and corresponding characteristics
3. Find the utterance ids corresponds to the behaviors, thoughts or feelings analyzed in step 2
4. Estimate the {dim} score and confidence of {speaker}
5. Output according to [OutputFormat]"""

CONSTRAINTS = """1. Analyze one excerpt at a time
2. The requirements of [Workflow] step 2:
   2.1 First analyze the behaviors, thoughts or feelings of {speaker} in the excerpt:
       - The analysis should be complete, comprehensive and detailed, and try to use the original words in the excerpt
       - Do not output what is unrelated to the {dim} level
   2.2 Then find the corresponding {dim} characteristics that the behaviors, thoughts or feelings reflect
       - The characteristics must match the Definition
3. Score and confidence rules:
   - Score is an integer from 0 to 100, where 50 is neutral.
   - 60-100: high level of {dim}; 40-60: neutral; 0-40: low level of {dim}.
   - Confidence is an integer from 0 to 100, reflecting how well the excerpt supports the score.
   - If the excerpt does not show clear high or low characteristics of {dim}, set score to null and confidence to a low value (0-30), and evidence ids to none.
   - The score must be an integer; do not use decimals.
4. Evidence rules:
   - If the excerpt clearly shows characteristics, output only the id numbers of the most relevant utterances, separated by ",".
   - If the score is null, evidence ids directly output "none".
   - Do not output the utterance content.
5. The excerpt may contain words from other people: questions or remarks from interviewers, reporters or audience members, quoted posts or other accounts. Analyze only the words of {speaker}; ignore any question, prompt, quotation or reaction from others. Do not treat another person's words as {speaker}'s own.
6. Output language: the text after "analysis:" must be written in Simplified Chinese (简体中文) — natural, plain Chinese that a reader can follow without the English original. Keep the field names "score", "confidence" and "evidence ids" exactly in English, and keep their values as numbers, so they can be parsed. When quoting the original words inside the analysis, you may keep them in the source language but must give the Chinese meaning right after.
7. Grounding: judge only on the text given in [Inputs]. Do not use any prior knowledge about {speaker} — not his office, his career, his reputation, his policies, nor anything he said elsewhere. Every claim in the analysis must be traceable to words that actually appear in the excerpt. If a trait is not visible in these words, do not infer it from who he is or from the topic alone.
8. Insufficient input: if the excerpt is only a link, a media placeholder, a single word, a slogan, or shorter than one complete sentence, then set score to null, confidence to at most 10, and evidence ids to none — for this dimension and for all five dimensions alike. Do not score a trait just because the topic suggests one."""

TEMPLATE = """## Role: [{role}]

## Profile:
{profile}

## Definition:
1. The Big Five personality theory summarizes human personality into five major dimensions: openness, conscientiousness, extraversion, agreeableness, and neuroticism
2. The definition of {dim}:
{dim_definition}

## Goals:
First summarize the contents that reflect the {dim} level of {speaker}, then estimate a {dim} score from 0 to 100, a confidence from 0 to 100, and the supporting evidence.

## Constraints:
{constraints}

## Abilities:
{abilities}

## OutputFormat:
{output_format}

## Workflow:
{workflow}

## Inputs:
{dialogues}

## Initialization:
Please analyze the excerpt data in [Inputs] of {speaker}, follow the [Definition], and execute according to the [Workflow]."""


def build_prompt(dim, speaker, dialogues):
    if dim not in DEFINITION:
        raise ValueError(f"unknown dimension: {dim}")
    return TEMPLATE.format(
        role=ROLE,
        profile=PROFILE,
        dim=dim,
        dim_definition=DEFINITION[dim].strip(),
        speaker=speaker,
        constraints=CONSTRAINTS.format(dim=dim, speaker=speaker),
        abilities=ABILITIES,
        output_format=OUTPUT_FORMAT,
        workflow=WORKFLOW.format(dim=dim, speaker=speaker),
        dialogues=dialogues,
    )


def build_all_dimension_prompts(speaker, dialogues):
    return {dim: build_prompt(dim, speaker, dialogues) for dim in DIMENSIONS}
