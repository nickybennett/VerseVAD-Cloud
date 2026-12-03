"""Result-independent measurement vocabulary shared by reporting surfaces."""

from dataclasses import dataclass

from versevad.adapters.nrc_emotion import EMOTION_CATEGORIES
from versevad.adapters.nrc_intensity import INTENSITY_CATEGORIES
from versevad.lexical_semantic.sensorimotor import SENSORIMOTOR_DIMENSIONS
from versevad.models import DIMENSIONS


DEFINITION_VERSION = "1.0"
VOLATILITY_SUBTITLE = "Mean absolute deviation from the lexical mean"


@dataclass(frozen=True)
class MeasurementDefinition:
    metric_id: str
    module_id: str
    display_label: str
    unit: str
    definition: str
    formula: str
    denominator_kind: str = ""
    missing_value_policy: str = "Unavailable when required evidence is absent."
    legacy_metric_id: str = ""
    dimension: str = ""
    category: str = ""
    resource_ids: tuple[str, ...] = ()
    redundancy_group: str = ""
    primary_caution: str = ""
    definition_version: str = DEFINITION_VERSION


def _profile_definitions():
    ratings = "rating_observations"
    for dimension in DIMENSIONS:
        yield MeasurementDefinition(
            f"vad.{dimension}.mean", "vad", f"Mean Normative {dimension.title()}",
            "normalized 0-1", f"Average normalized normative lexical {dimension}.",
            "sum(x) / n", ratings, legacy_metric_id=f"{dimension}_mean",
            dimension=dimension,
            resource_ids=("warriner_vad_2013", "nrc_vad_v1", "nrc_vad_v2_1"),
            redundancy_group="mean_and_normalized_load",
            primary_caution="Ratings describe included lexical evidence.",
        )
    for category in EMOTION_CATEGORIES:
        label = (
            f"{category.title()} Polarity Association"
            if category in {"positive", "negative"}
            else f"{category.title()} Association"
        )
        yield MeasurementDefinition(
            f"emotion.association.{category}.proportion", "emotion_association",
            label, "proportion of eligible lexical evidence",
            "Share of eligible lexical tokens or observed lexical types associated with this category.",
            "associated eligible count / eligible count", "eligible_lexical_tokens_or_types",
            "Zero with eligible evidence and no associations. Unavailable with no eligible evidence.",
            legacy_metric_id=f"{category}_association", category=category,
            resource_ids=("nrc_emotion_v0_92",),
            primary_caution="Category membership can overlap. Positive and negative identify polarity.",
        )
    for category in INTENSITY_CATEGORIES:
        yield MeasurementDefinition(
            f"emotion.intensity.{category}.mean", "emotion_intensity",
            f"Mean Normative {category.title()} Intensity", "source 0-1",
            "Mean rating among the included matches for this word–emotion category.",
            "sum(x) / n", ratings, "Unavailable when no category ratings match.",
            legacy_metric_id=f"{category}_intensity", category=category,
            resource_ids=("nrc_emotion_intensity_v1",),
        )
    for dimension in SENSORIMOTOR_DIMENSIONS:
        key = dimension.dimension_id
        label = key.replace("_", " ").title()
        yield MeasurementDefinition(
            f"sensorimotor.{key}.mean", "sensorimotor",
            f"Mean {label} Sensorimotor Strength", "Lancaster strength rating",
            f"Average normative {label.lower()} strength of included lexical entries.",
            "sum(x) / n", ratings, legacy_metric_id=key, dimension=key,
            resource_ids=("lancaster-sensorimotor-2020",),
        )
    yield MeasurementDefinition(
        "concreteness.mean", "concreteness", "Mean Lexical Concreteness", "source 1-5",
        "Average concreteness rating of included lexical entries.", "sum(x) / n", ratings,
        legacy_metric_id="concreteness_mean", resource_ids=("brysbaert-concreteness-2014",),
    )
    yield MeasurementDefinition(
        "frequency.mean_zipf", "frequency", "Mean Zipf Lexical Frequency", "Zipf",
        "Average supplied logarithmic SUBTLEX-US Zipf score.", "sum(x) / n", ratings,
        legacy_metric_id="frequency_mean", resource_ids=("subtlex-us-zipf-official",),
    )
    yield MeasurementDefinition(
        "aoa.mean_years", "aoa", "Mean Normative Age of Acquisition", "years",
        "Average normative acquisition age of included lexical entries.", "sum(x) / n", ratings,
        legacy_metric_id="aoa_mean", resource_ids=("kuperman-aoa-2012-erratum-supplement",),
    )
    yield MeasurementDefinition(
        "lexical_style.word_length.mean_characters", "word_length",
        "Mean Word Length", "alphabetic characters",
        "Average alphabetic character count per included word.", "sum(x) / n",
        "word_length_observations", legacy_metric_id="mean_word_length",
        resource_ids=("versevad_lexical_style",),
    )


# Fields in the configurable profile tables. The corresponding primary
# measurement and weighting supply the observation population and units.
PROFILE_STATISTICS = (
    ("median", "Median", "Middle value of the ordered observations.", "median(x)"),
    ("population_standard_deviation", "Population Standard Deviation",
     "Dispersion around the mean. Withheld for fewer than two observations.",
     "sqrt(sum((x - mean)^2) / n)"),
    ("first_quartile", "First Quartile (Q1)",
     "25th percentile using inclusive linear interpolation. Requires two observations.", "Q(0.25)"),
    ("third_quartile", "Third Quartile (Q3)",
     "75th percentile using inclusive linear interpolation. Requires two observations.", "Q(0.75)"),
    ("interquartile_range", "Interquartile Range (IQR)", "Width of the middle half.", "Q3 - Q1"),
    ("minimum", "Minimum", "Smallest included observation.", "min(x)"),
    ("maximum", "Maximum", "Largest included observation.", "max(x)"),
    ("observation_count", "Observation Count", "Number of values included in the statistic.", "n"),
    ("cumulative_value", "Cumulative Load", "Sum of included ratings.", "sum(x)"),
    ("value_per_100_observations", "Cumulative Load per 100 Observations",
     "Cumulative load rescaled to 100 observations, equivalent to 100 times the mean.", "100 * sum(x) / n"),
    ("above_midpoint_load", "Above-Midpoint Lexical Load", "Positive distance above 0.5.", "sum(max(x - 0.5, 0))"),
    ("below_midpoint_load", "Below-Midpoint Lexical Load", "Positive magnitude below 0.5.", "sum(max(0.5 - x, 0))"),
    ("net_midpoint_load", "Net Midpoint Lexical Load", "Signed balance of midpoint distances.", "above - below = n * (mean - 0.5)"),
    ("absolute_midpoint_load", "Absolute Midpoint Lexical Load", "Total distance from 0.5.", "above + below"),
    ("average_deviation_from_mean", "Mean-Centered Lexical Volatility",
     f"{VOLATILITY_SUBTITLE}. Observation order has no effect.", "sum(abs(x - mean)) / n"),
)


SOUND_DENOMINATORS = {
    "alliteration_density": "supported initial consonant occurrences",
    "assonance_density": "supported stressed vowel occurrences",
    "consonance_density": "supported consonant occurrences",
}


def _coverage_and_sound_definitions():
    for kind in ("token", "type"):
        population = "token occurrences" if kind == "token" else "observed lexical types"
        yield MeasurementDefinition(
            f"coverage.{kind}", "coverage", f"{kind.title()} Coverage", "proportion",
            f"Share of eligible {population} covered by accepted resource matches.",
            "matched eligible count / eligible count", f"eligible_lexical_{kind}s",
            "Unavailable when the eligible count is zero.",
        )
    for field, denominator in SOUND_DENOMINATORS.items():
        yield MeasurementDefinition(
            f"phonology.{field.replace('_', '.')}", "phonology",
            field.replace("_", " ").title(), "proportion",
            f"Share of {denominator} belonging to phonemes that repeat on the same physical line.",
            "supported occurrences of repeated phonemes / supported occurrences",
            denominator.replace(" ", "_"),
            "Unavailable when there are no supported occurrences.",
            legacy_metric_id=field,
            primary_caution="Every occurrence of each repeated phoneme is counted, including the first.",
        )
    for module, field, label, numerator, denominator in (
        ("pronunciation", "resolved_token_coverage", "Pronunciation Token Resolution Coverage",
         "Pronunciation tokens with resolved syllable and stress evidence", "eligible pronunciation tokens"),
        ("pronunciation", "resolved_unique_type_coverage", "Pronunciation Type Resolution Coverage",
         "Observed pronunciation types sufficiently resolved", "eligible pronunciation types"),
        ("pronunciation", "complete_line_coverage", "Complete Pronunciation Line Coverage",
         "Physical lines whose eligible pronunciations are all resolved", "eligible physical lines"),
        ("meter", "analyzable_line_coverage", "Meter Line Analyzability",
         "Physical lines with scorable rhythmic evidence", "eligible physical lines"),
        ("phonology", "line_ending_coverage", "Rhyme Ending Coverage",
         "Line endings with sufficient rhyme evidence", "eligible line endings"),
    ):
        yield MeasurementDefinition(
            f"{module}.{field.replace('_', '.')}", module, label, "proportion",
            f"{numerator} divided by {denominator}.",
            "supported count / eligible count", denominator.replace(" ", "_"),
            "Unavailable when the eligible count is zero.", legacy_metric_id=field,
        )


def _native_definitions():
    """Definitions for native methods that use their own evidence rules."""
    for field, label, definition, formula in (
        ("surface.type.token.ratio", "Type–Token Ratio",
         "Share of lexical token occurrences represented by distinct normalized surface types.", "types / tokens"),
        ("moving.average.type.token.ratio", "Moving-Average Type–Token Ratio (MATTR)",
         "Mean TTR over overlapping fixed-length windows of normalized surface forms. Default window of 50 tokens.",
         "mean(types in each window / window size)"),
        ("hypergeometric.distribution.diversity", "Hypergeometric Lexical Diversity (HD-D)",
         "Expected distinct normalized surface types in a sample without replacement, divided by sample size. Default sample of 42 tokens.",
         "sum(1 - choose(N - frequency, k) / choose(N, k)) / k"),
        ("measure.of.textual.lexical.diversity", "Measure of Textual Lexical Diversity (MTLD)",
         "Mean forward and reverse lexical factor length using normalized surface forms. Default TTR threshold of 0.72.",
         "mean(tokens / forward factors, tokens / reverse factors)"),
    ):
        yield MeasurementDefinition(
            f"lexical_style.{field}", "lexical_style", label,
            "tokens per factor" if "textual" in field else "proportion", definition, formula,
            missing_value_policy="Unavailable when configured window, sample, or factor evidence is insufficient.",
        )
    for polarity in ("positive", "neutral", "negative"):
        yield MeasurementDefinition(
            f"vader.{polarity}.proportion", "vader", f"VADER {polarity.title()} Proportion",
            "proportion", "Native VADER polarity share for the input at the stated level.",
            "VADER native polarity normalization",
        )
    yield MeasurementDefinition(
        "vader.compound.score", "vader", "VADER Compound Score", "normalized -1 to 1",
        "VADER's rule-adjusted signed compound score for the input at the stated level.",
        "VADER native compound normalization",
        primary_caution="The document score uses the whole input. Sentence summaries use separately scored sentences.",
    )
    yield MeasurementDefinition(
        "versemap.standardized.feature.value", "versemap", "VerseMap Standardized Feature Value",
        "reference standard deviations",
        "Difference from a registered reference mean in units of its reference standard deviation.",
        "(value - reference mean) / reference SD",
    )
    yield MeasurementDefinition(
        "versemap.full.space.distance", "versemap", "VerseMap Full-Space Distance",
        "weighted standardized distance", "Distance over shared usable registered features.",
        "sqrt(sum(weight * (query z - reference z)^2) / sum(shared weight))",
        "shared_registered_feature_weight",
        primary_caution="Neighbor eligibility uses the configured shared-weight threshold.",
    )
    yield MeasurementDefinition(
        "readability.vv.pre", "readability", "VerseVAD Poetic Reading Ease", "score 0-100",
        "Experimental index combining configured lexical, structural and syllabic components.",
        "See the retained readability summary and configuration for component values and weights.",
        primary_caution="Report alongside conventional readability measures and the evidence requirements.",
    )
    for field, label, definition, formula in (
        ("pronunciation.coverage", "Readability Syllable Coverage",
         "Readability words with dictionary or override syllable counts divided by the readability word count.",
         "dictionary or override words / readability words"),
        ("flesch.reading.ease", "Flesch Reading Ease",
         "Conventional reading ease using words per sentence and syllables per word.",
         "206.835 - 1.015 * words / sentences - 84.6 * syllables / words"),
        ("flesch.kincaid.grade", "Flesch-Kincaid Grade Level",
         "Conventional grade estimate using sentence length and syllable density.",
         "0.39 * words / sentences + 11.8 * syllables / words - 15.59"),
    ):
        yield MeasurementDefinition(
            f"readability.{field}", "readability", label,
            "proportion" if field.endswith("coverage") else "score",
            definition, formula,
        )
    for module, field, label, unit, definition, formula in (
        ("lexical_style", "lexical.token.count", "Lexical Token Count", "tokens",
         "Token occurrences eligible under shared lexical preprocessing.", "count(eligible token positions)"),
        ("lexical_style", "normalized.surface.type.count", "Normalized Surface Type Count", "types",
         "Distinct normalized observed lexical forms.", "count(distinct normalized forms)"),
        ("structure", "physical.line.count", "Physical Line Count", "lines",
         "Physical source lines under preserved lineation.", "count(physical lines)"),
        ("part_of_speech", "token.share", "Part-of-Speech Token Share", "proportion",
         "Share of eligible contextual token tags within the stated grammatical grouping.", "category tokens / eligible tokens"),
        ("pronunciation", "stress.density", "Lexical Stress Density", "proportion",
         "Share of resolved syllables with primary or secondary lexical stress.", "stressed syllables / resolved syllables"),
        ("meter", "mean.fit", "Mean Meter Candidate Fit", "score",
         "Average configured alignment fit from the lines supplying candidate scores.", "mean(included line fits)"),
        ("phonology", "rhyme.density", "Rhyme Density", "proportion",
         "Share of analyzable line endings in a within-stanza exact rhyme pair.", "analyzable endings in exact pairs / analyzable endings"),
        ("inherited_form", "consistency.index", "Inherited-Form Consistency Index", "weighted score",
         "Agreement with the selected profile over available scored evidence.", "sum(weight * evidence score) / available evidence weight"),
        ("inherited_form", "candidate.margin", "Inherited-Form Candidate Margin", "score difference",
         "Consistency difference between the selected and runner-up comparable candidates.", "selected consistency - runner-up consistency"),
        ("poetry_id", "categorical.centroid.distance", "PoetryID Categorical Centroid Distance", "normalized VAD distance",
         "Distance from the work's fixed-profile VAD coordinates to the categorical archetype centroid.", "Euclidean distance in normalized VAD space"),
        ("trajectory", "region.mean", "Lexical Trajectory Region Mean", "rating scale",
         "Mean of included lexical ratings for the stated sequential region.", "sum(region ratings) / region rating observations"),
        ("corpus", "equal.work.mean", "Equal-Work Mean", "measurement unit",
         "Arithmetic mean across available work-level estimates.", "sum(available work estimates) / available works"),
        ("corpus", "token.pooled.mean", "Token-Pooled Mean", "measurement unit",
         "Mean across included rating observations pooled from eligible works.", "sum(work mean * work count) / sum(work count)"),
    ):
        yield MeasurementDefinition(f"{module}.{field}", module, label, unit, definition, formula)


PRIMARY_MEASUREMENTS = tuple(_profile_definitions())
MEASUREMENTS = {
    definition.metric_id: definition
    for definition in (*PRIMARY_MEASUREMENTS, *_coverage_and_sound_definitions(), *_native_definitions())
}
PROFILE_MEASUREMENTS_BY_LEGACY = {
    (definition.module_id, definition.legacy_metric_id): definition
    for definition in PRIMARY_MEASUREMENTS
}
