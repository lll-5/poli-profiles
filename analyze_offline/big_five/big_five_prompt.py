from big_five_definition import DEFINITION, DIMENSIONS

ROLE = "Master of Big Five Personality Theory"

PROFILE = """- language: English
- description: You are a master of the Big Five personality theory and are familiar with the specific meaning and characteristics of the five Big Five personality dimensions."""

ABILITIES = """1. You have professional knowledge of the Big Five personality theory
2. You have a strong ability to understand dialogue context
3. You are a psychology expert"""

OUTPUT_FORMAT = """[Dialogue 1]
- analysis:
- level:
- utterance ids:

[Dialogue 2]
...

[Dialogue 3]
..."""

WORKFLOW = """1. Analyze the participants and topics of the dialogue
2. Analyze the behaviors, thoughts or feelings that reflect the {dim} level of {speaker} and corresponding characteristics
3. Find the utterance ids corresponds to the behaviors, thoughts or feelings analyzed in step 2
4. Judge the {dim} level of {speaker}
5. Output according to [OutputFormat]"""

CONSTRAINTS = """1. Analyze one dialogue at a time
2. The requirements of [Workflow] step 2-
   2.1 First analyze the behaviors, thoughts or feelings of {speaker} in the dialogue:
       - The analysis should be complete, comprehensive and detailed, and try to use the original words in the dialogue
       - Do not output what is unrelated to the {dim} level
   2.2 Then find the corresponding {dim} characteristics that the behaviors, thoughts or feelings reflect
       - The characteristics must match the Definition
       - If there are no contents that match the characteristics in the [Definition], the {dim} level should be judged as "uncertain"
3. The level choices of [Workflow] step 3:
   - uncertain: The dialogue does not show high or low level characteristics of {dim}
   - high: The dialogue shows high-level characteristics of {dim}
   - low: The dialogue shows low-level characteristics of {dim}
3.1 The dialogue may include questions or remarks from interviewers, reporters, or other speakers. Analyze only the words spoken by {speaker}; ignore any question, prompt, or reaction from others. Do not treat another speaker's words as {speaker}'s own.
4. The requirements of [Workflow] step 4:
   - If you judge the {dim} level is "uncertain", the utterance id will directly output "none"
   - Output only the id numbers of the most relevant utterances, separated by ","
   - Do not output the utterance content"""

TEMPLATE = """## Role: [{role}]

## Profile:
{profile}

## Definition:
1. The Big Five personality theory summarizes human personality into five major dimensions: openness, conscientiousness, extraversion, agreeableness, and neuroticism
2. The definition of {dim}:
{dim_definition}

## Goals:
First summarize the contents that reflect the {dim} level of {speaker}, and then judge the {dim} level.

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
Please analyze the dialogue data in [Inputs] of {speaker}, follow the [Definition], and execute according to the [Workflow]."""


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
