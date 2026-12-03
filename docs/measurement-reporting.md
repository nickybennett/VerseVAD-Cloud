# Measurement Reporting and Export Compatibility

VerseVAD's configurable lexical profiles use the result-independent primary
definitions in `src/versevad/measurement_definitions.py`. That module assigns
labels, definitions, units, legacy identifiers, and denominator conventions.
`profile_aggregation.py` computes summaries from retained lexical evidence,
and `workspace_profiles.py` connects each result to its definition. Native
modules still own their numerical methods and publish their configuration and
evidence in module audit tables.

## Scope, weighting, and evidence

Resource coverage counts eligible matched token positions or normalized
observed forms. A retained multiword expression can cover several positions
and supply one rating. A type-weighted statistic can include several different
observed forms only once when they resolve to the same resource entry. The
profile export records both the coverage type identity and the separate
statistic type identity, together with the rating count and distinct entries
where the evidence supplies them.

Emotion association rows count qualifying eligible tokens or observed types,
with all eligible tokens or types in the denominator. The ten association
categories include eight emotion labels and two polarity labels. If that
denominator exists and a category has no matches, the rate is zero. An empty
eligible denominator leaves the rate unavailable. Intensity means use the
ratings available for each of the eight emotion categories. No matching
ratings leaves the mean empty, while a supplied zero is a valid rating.

Population SD and inclusive linear-interpolation quartiles are withheld for
singleton primary profiles. Mean-Centered Lexical Volatility is mean absolute
deviation from the lexical mean. Its value is independent of observation
order. Per-100 midpoint loads divide by rating observations, including one
observation per retained phrase at token weighting. The per-100 net load is
100 times the mean less the normalized midpoint. Use the native audit when a
different module or comparison uses a different population.

Pronunciation looks up preserved contraction spans once, while shared lexical
preprocessing can retain multiple lexical tokens from the same contraction.
Readability has its own word eligibility and can use syllable counts when
stress remains ambiguous. Strict pronunciation resolution, complete line
coverage, meter analyzability, and rhyme ending coverage each have their own
evidence requirements. Sound densities pool the supported phoneme occurrences
across lines. The numerator includes every occurrence of a phoneme that meets
the repetition rule within its line, including the first occurrence.

## Reading the export

- `Master_Metrics.csv` contains primary profiles and selected native results.
  It adds availability, denominator and numerator counts where recorded,
  phrase count, statistic type, and type identity metadata where available.
- `All_Profiles.csv` retains statistics such as quartiles and midpoint load.
  `Selected_Profiles.csv` records the selected subset. The two coincide when
  the selection includes all available profiles.
- `Profile_Statistics.csv` serializes available secondary profile results as
  long-format rows in Single Poem and Other Text exports. Its measurement IDs
  join to the measurement dictionary.
- `Work_Summary.csv` retains its established summary columns.
  `Work_Summary_Provenance.csv` identifies the resource and profile selected
  for each populated cell. The summary prefers stopword-excluded token
  weighting, then falls back to other profiles using the existing precedence.
  Native results retain their own evidence scope.
- `Metric_Dictionary.csv` retains its schema 3.0 columns.
  `Comprehensive_Measurement_Dictionary.csv` provides registered definitions
  independent of the current work, with parameterized profile statistics.
  `Export_Field_Dictionary.csv` indexes the actual files and headers in the
  package. Legacy module fields can require their native methodology or
  configuration records for interpretation.
- `Metric_Aliases.csv` maps registered module and legacy identifier pairs.
  `Measurement_Guide.txt` documents weighting, missingness, algebraic
  relationships and the manifest exclusions.

This is an additive change to export schema 3.0. Stable primary identifiers
and retained audit paths remain usable. Measurement definitions have a
separate version. Older saved runs retain their original methods. An export
cannot reconstruct unavailable historical resource or evidence metadata from
a current default.

When adding a configurable metric, register its stable self-contained
definition and legacy identifier, reuse the analytical result, and verify a
fixture with zero eligible or matched observations as appropriate. Use
`scripts/validate_complete_audit.py` on a generated archive. The local
`scripts/reproduce_audit_fixture.py` replays the supplied complete-audit
fixture and checks resource identity, preprocessing, profile results and
native report statistics. Keep the supplied fixture and its generated audit
outside source control.
