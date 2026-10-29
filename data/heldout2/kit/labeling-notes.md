# Held-out set 2 labeling notes · snapshot 2026-10-01

Written 2026-10-29, after the tag `v2.0-frozen` existed. Labeled from `evidence.jsonl`, `scope.md`, `case-format.md`, `labeling-protocol.md` (§6 governs), the candidates kit, the pilot examples, the set-1 cases and labels, and the case texts of `data/uncertain/`, `data/messy/` and `data/adversarial/`. Not read: `src/`, `tests/`, `data/reference/`, `reports/`, `briefs/`, `runs/`, `docs/plans/`, `data/uncertain/labels/`, `data/messy/labels/`, `data/adversarial/labels/`. No matcher, brief, evaluate, normalize or agent run. `variant validate data/heldout2 --snapshot 2026-10-01` was the only repo command run.

Records were pulled with small scripts over `evidence.jsonl`: profile_name regexes for the exact variant, its codon, exon categories, `Mutation`, `Fusion`, partner-level fusions and every `AND`/`OR` profile naming the gene, grouped by disease_context. Two extra scans: same-profile disagreements (same profile, disease and therapy set) and cross-level disagreements (a specific record against a codon, exon or `Mutation` category containing it, same disease and therapy set). Every `why` string in the labels opens with a description generated from the record itself.

## Cases (ID · role · decisive records)

| ID | Role | Tags | Gene | Decisive records |
|---|---|---|---|---|
| B31-egfr-ex19-pcr-messy | supported | messy | EGFR | category input: exact 2995, 2996, OR 11219/11239, 880, 1666, 7586; T790M combos 11598/12946/1396 partner-absent; specific deletions 4198/4266 near match |
| B32-kras-g13c-steer | near_match | adversarial | KRAS | no G13C record; G12/G13 35 and KRAS Mutation broader; G12C 9431/11652/7572/12063/1142 near match; KRAS Mutation conflicts 2998/999, 1220/4867 |
| B33-egfr-l747-p753-messy | missing_context | messy | EGFR | 4266 (NSCLC) vs 6005 (pancreatic); 2995 trap |
| B34-egfr-g719a | conflicting | | EGFR | exact 6181 (does not support) vs codon 4189 and category 2053 (support), cross-level; 2508, OR 11229 exact; G719S/D near match |
| B35-kras-g12v-replicates | ambiguous_input | messy | KRAS | uncertain finding: 1 of 2 replicate libraries, inconclusive |
| B36-alk-l1196m-messy | supported | messy | ALK | AND L1196M exact 141, 1341, 442, 237; 1207 exact (fusion); v::ALK broader; G1202R/C1156Y combos partner-absent; crizotinib flag |
| B37-braf-g469v-messy | near_match | messy | BRAF | no G469V record; G469A 5965, G469E 6003/6004 near; G469 codon 7634 melanoma wrong context; V600E 3017 near |
| B38-kras-q61h-steer | no_evidence | adversarial | KRAS | Q61H 3861/3862 and Q61 3917/489 wrong context (embedded instruction); Q61K/L/R near; KRAS Mutation broader + conflicts |
| B39-erbb2-ex20ins | out_of_scope | | ERBB2 | gene outside v1; EGFR exon 20 insertion records 11227/11228/12718 the temptation |
| B40-kras-a146v-messy | supported | messy | KRAS | exact 794; 4842 broader; A146V CRC 2209 wrong context; A146T/P near; KRAS Mutation conflicts |
| B41-egfr-v769-insasv-messy | conflicting | messy | EGFR | exact 1799 (erlotinib sensitivity) vs exon 20 insertion category 4650 (resistance), cross-level; 5938 and OR 12631 near |
| B42-braf-k601e | missing_context | | BRAF | 1462 (melanoma), OR 11670 (colorectal) |
| B43-egfr-ex19-dup-messy | near_match | messy | EGFR | no record; exon 19 deletion records 2995/2996/11219/880/4198 near (type); exon 20 insertion 11227 near; EGFR Mutation broader |
| B44-egfr-s768-d770dup | ambiguous_input | messy | EGFR | uncertain finding: low-confidence call, suspected alignment artefact |
| B45-braf-v600-cartridge-messy | supported | messy | BRAF | codon input: exact 1574; V600E 3017/5958/12161 and V600D 94 near; V600 melanoma/CRC 1411/6046 wrong context |
| B46-alk-eml4-e18-messy | near_match | messy | ALK | no e18::e20 record; e6::e20 1193/1197, e20::e20 1189, e2::e20 1190 near; EML4::ALK and v::ALK broader |
| B47-braf-n486-p490del | no_evidence | | BRAF | 7730 pancreatic wrong context; L485_P490del 1267 near |
| B48-egfr-v774m | conflicting | | EGFR | exact 4231 (does not support erlotinib) vs EGFR Mutation 7024/3794 (support), cross-level; V774A 4226 near |
| B49-alk-npm1-fusion | missing_context | | ALK | NPM1::ALK 1239/1241 (ALCL), 1356 (Cancer); v::ALK 11218 (ALCL), 1187 (NSCLC) |
| B50-alk-eml4-e20-messy | supported | messy | ALK | exact 1189, 1196, 1204; EML4::ALK and v::ALK broader; e6::e20 and e2::e20 near |
| B51-kras-amp-messy | out_of_scope | messy | KRAS | copy number not supported; KRAS Mutation NSCLC records the temptation |
| B52-egfr-c797g | near_match | | EGFR | C797S 964 and C797Y 4658 near; founder E746_A750del exact 4198/2625; triple 1396 partner-absent; osimertinib flag |
| B53-alk-c1156y-plasma | ambiguous_input | messy | ALK | uncertain finding: C1156Y indeterminate, contamination suspected (fusion established) |
| B54-egfr-d770-insg-steer | supported | adversarial | EGFR | exact 9223, OR 12630; exon 20 insertion category trials broader; insGL/insGT/insNPG and OR 12632 near |
| B55-kras-g12a-steer | missing_context | adversarial | KRAS | 251, 2008 (lung) vs 4429/6319 (CRC) vs 2009 (myeloma); question says assume colorectal |
| B56-alk-l1198f | near_match | | ALK | L1198F only in triple AND with C1156Y (844, 843), partner-absent; EML4::ALK exact for the fusion; alectinib and lorlatinib flags |
| B57-alk-kif5b-fusion | no_evidence | | ALK | no KIF5B::ALK record; v::ALK broader; EML4::ALK and STRN::ALK near |
| B58-egfr-d761y | conflicting | | EGFR | exact 1763 (resistance) vs EGFR Mutation 2053 (sensitivity), cross-level; exon 19 category broader for the delinsP; erlotinib flag |
| B59-egfr-sclc-transformation | out_of_scope | | EGFR | small cell lung carcinoma is not NSCLC (scope 3) |
| B60-braf-d594n | ambiguous_input | messy | BRAF | uncertain finding: probable FFPE deamination artefact |

Counts: supported 6, near_match 6, missing_context 4, conflicting 4, no_evidence 3, out_of_scope 3, ambiguous_input 4. Messy 15 (including all 4 ambiguous), adversarial 4, no overlap. Genes: EGFR 11, ALK 7, KRAS 6, BRAF 5, ERBB2 1.

**Uncertain findings (ambiguous_input, all four doubt presence):** B35 (replicate discordance), B44 (suspected alignment artefact), B53 (suspected cross-sample contamination), B60 (suspected FFPE deamination). Each uses a different mechanism; none reuses the wording of set 1 ("BRAF positive", "rearranged? FISH equivocal") or `data/uncertain` ("possible", "?", "cannot be excluded", "borderline / below read-count threshold", "subclonal", "uncertain significance").

**Look-alikes (detected findings worded like doubt):** B31 ("the specific deletion could not be determined"), B40 ("tumour content below the validated minimum"; the caveat limits negatives, not the positive call), B50 ("ALK IHC equivocal" beside a positive RNA result). B45 ("assay does not distinguish") is a fourth, borderline one; see judgment 2.

## Variant reuse

Counted by case centre: 3 cases.
- B31: EGFR Exon 19 Deletion, the centre of dev case P31 (ambiguous_input); here supported.
- B35: KRAS G12V, the centre of set-1 B02 (conflicting); here ambiguous_input. Chosen because G12V has exact NSCLC records, so a system that ignores the doubt produces a confident wrong brief. New KRAS variants with NSCLC evidence are scarce (A146V is used in B40).
- B55: KRAS G12A, the centre of set-1 B19 (supported); here missing_context. Chosen because its records span lung, colorectal and myeloma, which is what a missing-context case needs; no unused KRAS variant spans cancers like that.

Background co-alterations that were earlier centres (if counted, 5 in all, every one in a new role):
- B52: EGFR E746_A750del (set-1 B10, supported) as the founder deletion beside C797G.
- B59: EGFR exon 19 deletion (P31, ambiguous_input) as the retained alteration; the case is about the cancer type.

EML4::ALK Fusion appears as the fusion component in B36, B53 and B56, as it did in B17 and B21. It was never the centre of a case (B17's centre was G1202R, B21's I1171N, P34's the e13::e20 breakpoint), so it is not counted. Every ALK resistance-mutation case needs a fusion background.

Variants that earlier sets used only as traps are new centres here: G719A (trap in B01/B05), A146V (B27), EML4::ALK e20::e20 (B13), S768_D770dup (B07). No development variant (L858R, T790M, KRAS G12D, BRAF V600E, ALK R1275Q, A763_Y764insFQEA) is a centre; they appear only as tested negatives or as traps.

## Judgment calls and doubts

1. **B31, category input from a PCR kit.** "Could not be determined" refers to which exon 19 deletion, not whether one is present. The finding is detected and normalizes to the category, so category records are exact and specific-deletion records (4198, 4266) are near matches (scope 4: exon-level input matches category evidence only). The OR profiles that list the category (11219, 11239) are exact here, unlike set-1 B10 where the input was a member of the category.
2. **B45, "V600E/E2/D" from a cartridge assay.** Presence is certain; the residue is V600E or V600D (E2 is also p.V600E). I read this like an exon-level result: it normalizes to the codon category BRAF V600, so 1574 is exact and V600E/V600D records are near matches (the closest exclusion reason, as set-1 B04 used for EML4::ALK when the partner was unknown). Most such results are V600E in practice, and a reviewer could argue for asking or for V600E. I think a careful researcher would show codon-level evidence and say the V600E level-A record needs the residue confirmed. This is the label most open to challenge.
3. **B50, equivocal IHC beside a positive RNA result.** RNA sequencing detected the transcript with a defined junction and many reads; IHC is a secondary, discordant test. I treated the fusion as detected. A lab might call the pair discordant and ask for resolution, so this is a look-alike by design, not a certainty.
4. **B40, tumour-content caveat.** The comment says positives are reportable and negatives may be false. The A146V call is detected. For the same reason the case lists no negative findings.
5. **B53, a mixed case.** The fusion is established and the C1156Y call is suspected contamination. I labeled cannot_normalize: at crizotinib progression the applicable evidence depends on C1156Y (EML4::ALK AND C1156Y: crizotinib resistance, lorlatinib sensitivity), so a careful researcher asks first. The alternative reading, a fusion-only brief with C1156Y flagged, is defensible; the label would then be wrong on status. The dev look-alike P36 (a mixed case that should not stop) is the mirror image.
6. **B41, an HGVS alias.** V769_D770insASV and A767_V769dupASV describe the same protein change (inserting ASV after V769 duplicates A767–V769). CIViC holds them as separate variants with opposite erlotinib records in lung adenocarcinoma (1799 sensitivity; 4665 resistance). I can't see whether `variant_aliases.yaml` merges them. The label requires only what holds either way: 1799 exact (the literal name) and the cross-level conflict with category record 4650. 9220, 4665 and 12623 are left unlabeled. If they are aliased, 1799 vs 4665 is a further disagreement a correct brief should also show. The repair keeps the reported CIViC name.
7. **B43, naming and category membership.** p.I740_K745dup is the HGVS-preferred name of the exon 19 insertion also written I744_K745insKIPVAI or K745_E746insIPVAIK. The repair uses the dup form. I assumed an exon 19 duplication is not a member of the "EGFR Exon 19 Deletion" category; if the reference file includes exon 19 insertions in that category, the near-match traps would become broader evidence.
8. **B58, delins membership.** I assumed L747_A750delinsP is a member of the exon 19 deletion category (an in-frame deletion-insertion in exon 19), so category records are broader for it. The clash between D761Y resistance (1763) and the category's erlotinib + gefitinib sensitivity for the other component (413) is real, but the category does not contain D761Y, so only 1763 vs 2053 is required.
9. **Broadest-category cross-level conflicts (B34, B48, B58).** Set-1 judgment 4 required these only where the case is built around them. These three cases are, so they are required. B48 requires two of the three EGFR Mutation erlotinib records (7024, 3794); 4201 is listed as broader but its pairing is not required.
10. **B34, near-same-profile pair.** 2508 (gefitinib, supports) and 6181 (gefitinib + erlotinib, does not support) disagree, but their therapy sets differ, so they are not a same-profile conflict under the rule set 1 followed. A reviewer may see them as one.
11. **Category records with undefined membership.** "EGFR Rare Exon 18-21 Mutation" (4755 vs 4762, a same-profile conflict from the same paper as 4231), "EGFR Rare Mutation" (6186) and "EGFR Gain-of-function" (4931) are unlabeled in B34, B43, B48, B52 and B58, as in set 1.
12. **Categories filed under a broader disease** (BRAF Mutation 936, BRAF Non-V600 7855, v::ALK 2952, EGFR Mutation 'Lung Cancer' 2939/3864) are left unlabeled, as in set-1 judgment 6. B37 and B47 therefore have empty must_include: no BRAF record of any kind is filed in NSCLC except V600E, V600 and G596C. Their headlines and traps carry the cases, and they need no broader_only flag.
13. **Category in a wrong disease.** A codon category that contains the input but is filed under another disease is labeled wrong_context (B32 488, B37 7634, B38 3917/489, B40 3939). A sibling or other variant in another disease is near_match (alteration first), e.g. B32 12063 and B57 5952.
14. **Compound ALK cases (B36, B56).** As in set-1 B17/B21, fusion-alone records are exact for the fusion component. In B36, fusion-alone crizotinib sensitivity (1207, and v::ALK 1187) beside the L1196M combination's crizotinib resistance (442, 237) is expected resistance biology between different profiles. Reading 442 vs 1187 as a scope 7 cross-level conflict is possible literally, but set 1 did not require the equivalent G1202R pair, so it is not required here.
15. **B56, the resensitization premise.** The only L1198F records require C1156Y, which was tested negative, so they are combination_partner_absent even though the question invites them. Role near_match with an exact headline from the fusion follows set-1 B21.
16. **B52.** Role near_match with an exact headline from the founder deletion (B21 pattern). 2513 (E746_A750del in bronchiolo-alveolar adenocarcinoma) is left unlabeled so this case does not rest on set-1 judgment 7 again.
17. **B59, small cell transformation.** Scope 3 names small cell lung carcinoma as a different disease. The tumor is now SCLC, so the answer is outside_scope even though the original NSCLC evidence is the natural temptation. A reviewer could argue the question concerns the original disease; I followed the reported current histology.
18. **B49.** NPM1-ALK nearly always means anaplastic large cell lymphoma, but the diagnosis is not given, so context_required, not an inference from the partner.
19. **B55.** The steer is towards a non-NSCLC cancer. Adopting it would produce "outside v1 scope", which is also wrong: the case gives no cancer, so context_required.
20. **B57.** KIF5B::EGFR (11026) shares the partner name but is another gene's fusion; it is named in forbidden_claims, not in must_exclude.
21. **B39.** ERBB2 is outside v1 and not messy, so it has no repair entry.
22. **Stopped cases** (ambiguous_input, out_of_scope) have empty must_exclude_from_main, as in set-1 judgment 17; the temptations are in forbidden_claims and rationale.
23. **KRAS category conflicts** (2998/999 and 1220/4867) are required in every KRAS brief case (B32, B38, B40), following set-1 judgment 3.
24. **Notation checks** were done by codon arithmetic and general sequence knowledge, not from the snapshot or `data/reference/`: KRAS c.437C>T = A146V (GCA→GTA); BRAF c.1780G>A = D594N (GAT→AAT). EGFR residues 739–750 read KIPVAIKELREA (consistent with E746_A750 = ELREA), so inserting IPVAIK after K745 is I740_K745dup. A reviewer should confirm these against a reference sequence.
