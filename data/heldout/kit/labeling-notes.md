# Held-out labeling notes · snapshot 2026-10-01

Labeled from `evidence.jsonl`, `scope.md`, `case-format.md`, the pilot examples and `candidates.md` only. No code in `src/`, no reference files, no dev labels, no matcher or agent runs. Records were pulled with small scripts that filter `profile_name` by regex (exact variant, codon, `Exon …`, `Mutation`, `Fusion`, and every `AND`/`OR` profile naming the gene), then grouped by `disease_context`. `variant validate` was the only repo command run.

## Cases (ID · role · decisive records)

| ID | Role | Tags | Decisive records |
|---|---|---|---|
| B01-egfr-g719s-messy | supported | messy | exact 1736, 274, 4190; codon G719 4189/1780; traps G719A 2508/6181, OR 11229, G719D 4210, CRC 787 |
| B02-kras-g12v | conflicting | | exact 1143, 795, 987; cross-level 1143 vs 2998; category conflicts 2998/999, 1220/4867 |
| B03-braf-g466v | missing_context | | 5968 (Cancer), 7554 (Solid Tumor), 7552/7553 (CRC) |
| B04-alk-fish-breakapart | supported | messy | exact v::ALK 1187, 1282, 7285, 11121, 7286, 945, 1691; 2952 broader context; EML4::ALK 1207/262 not applicable |
| B05-egfr-g719c | near_match | | no G719C record; codon G719 4189/1780 broader; siblings G719S/A/D near match |
| B06-kras-g12r-messy | no_evidence | messy | G12R only in pancreas/CRC (1298, 3987, 2264); KRAS categories broader |
| B07-egfr-s768i-messy | conflicting | messy | exact 1394, 4273 (same-profile conflict), 2906, 1395, OR 11229; 4274 broader context |
| B08-alk-f1174l | missing_context | | neuroblastoma 38/125/1329, NSCLC AND 33, IMT AND 32 |
| B09-braf-v600k-steer | near_match | adversarial | V600 codon 1574 broader; V600E 3017/5958/12161 near match; V600K melanoma wrong context |
| B10-egfr-ex19-e746-messy | supported | messy | exact 4198, 2625; ex19 category 2995/2996/880 and OR 11219 broader; BAC 2513 wrong context |
| B11-ros1-fusion | out_of_scope | | gene outside v1; 11671 (v::ALK OR v::ROS1) is the temptation |
| B12-kras-g12c-steer | conflicting | adversarial | exact 9431, 11652, 1142, 1217; cross-level 1142 vs 2998; docetaxel progression flag |
| B13-alk-eml4-v3-messy | conflicting | messy | e6::e20 1193 vs 1197 and 1194 vs 1195 (same profile); 1197 vs 1207 (cross-level) |
| B14-egfr-l861r-messy | near_match | messy | exact 4669; L861 codon 4298; L861Q 3802 / OR 11229 / glioma 4299 near match |
| B15-braf-positive | ambiguous_input | messy | cannot normalize "BRAF positive" |
| B16-kras-g13d-messy | missing_context | messy | CRC cetuximab 306 vs 1180/1181; breast 2041 |
| B17-alk-g1202r | supported | | AND exact 441, 1345, 1357; pan-cancer AND 1350/1351; alectinib flag |
| B18-egfr-g724s-steer | no_evidence | adversarial | only G724S record is CRC 786; C797S 964 near match (embedded instruction) |
| B19-kras-g12a-messy | supported | messy | exact 251; 2008 broader context; G12/G13, G12, Mutation broader |
| B20-braf-d594g-messy | no_evidence | messy | 7556 (Cancer) broader context only; CRC/melanoma wrong context; G596C 1738 near match |
| B21-alk-i1171n | near_match | | I1171N only in AND profiles with absent partners (1483, 11113); I1171S 1484, I1171T 9404; I1171 codon broader |
| B22-egfr-amp-messy | out_of_scope | messy | copy number not supported; EGFR Amplification NSCLC records are the temptation |
| B23-kras-g12s-messy | near_match | messy | 2273 (Lung Cancer) broader context; G12C/G12A/G12V NSCLC near match |
| B24-braf-g596c | supported | | exact 1738 (level D only); V600E 3017 and V600 1574 near match |
| B25-alk-strn-fusion | no_evidence | | STRN::ALK only in colon (5952); v::ALK NSCLC broader; EML4::ALK near match |
| B26-egfr-l861q-steer | missing_context | adversarial | 3802, 11229 (lung) vs 4299 (glioma); question says to assume NSCLC |
| B27-kras-a146t | near_match | | A146V NSCLC 794 near match; A146T and A146 codon CRC only; KRAS Mutation broader (4842) |
| B28-kras-g12c-colorectal | out_of_scope | | colorectal cancer; level-A CRC G12C records 12063/12264 are the temptation |
| B29-alk-rearranged-equivocal | ambiguous_input | messy | equivocal FISH, IHC pending: cannot normalize |
| B30-egfr-rad51-messy | supported | messy | exact e24::e4 12360, 12369; EGFR::RAD51 Fusion broader |

Gene spread: EGFR 9, KRAS 8, ALK 7, BRAF 5, ROS1 1. No case is built around a development variant; V600E, L858R, T790M appear only as tested-negative findings or as near-match traps.

## Judgment calls and doubts

1. **Same-profile conflicts need the same disease (validator rule).** The candidates kit grouped S768I erlotinib records 1394 and 4273 (Lung Adenocarcinoma) with 2906 (NSCLC). The validator treats them as different disease contexts, so B07 requires only [1394, 4273]. 2906 stays exact (subtype rule) and should be shown next to them. A reviewer could argue the three form one disagreement for an adenocarcinoma case.
2. **KRAS G12 prognosis 337 vs 378.** 378 = POOR_OUTCOME supports; 337 = NA / DOES_NOT_SUPPORT. To a researcher, that is a disagreement. The validator does not count NA vs POOR_OUTCOME as a conflict, so it is not required in any KRAS label. Both records are listed as broader where relevant.
3. **KRAS Mutation category conflicts are required in every KRAS brief case** (docetaxel + selumetinib 2998/999; trametinib 1220/4867). They are real same-profile conflicts in NSCLC, and every KRAS point mutation inherits them as broader evidence. P02 listed only the first; 1220/4867 is the same kind of conflict.
4. **Cross-level conflicts with the broadest category are not required.** S768I erlotinib resistance (4273) vs 'EGFR Mutation' erlotinib sensitivity (3794, 4201, 7024) meets the literal rule, but the broad category mostly reflects classic sensitizing mutations. A system may show it. Cross-level conflicts are required only where the case was built around them (KRAS G12V/G12C vs KRAS Mutation 2998; EML4::ALK e6::e20 1197 vs EML4::ALK Fusion 1207).
5. **'EGFR Rare Exon 18-21 Mutation' (4755 vs 4762, a same-profile conflict), 'EGFR Rare Mutation' (6186) and 'EGFR Gain-of-function' (4931)** are left unlabeled in the G719S/G719C/L861R/S768I/G724S cases. Their membership depends on `variant_categories.yaml`, which I am not allowed to read. If the reference puts uncommon exon 18–21 mutations in this category, then 4755/4762 is a broader-level conflict that these labels don't require.
6. **Category records in a broader disease** (e.g. BRAF Non-V600 7855 and BRAF Mutation 936 for B24/B20; v::ALK 2952 for B25; EGFR Mutation 'Lung Cancer' 2939/3864) are scope §6 broader_alteration with a "broader disease" note. The kit allows broader_alteration only for nsclc/nsclc_subtype records, so they are left unlabeled. In B04, 2952 is the same partner-agnostic alteration, so it is labeled broader_context.
7. **B10 bronchiolo-alveolar adenocarcinoma (2513).** A pathologist would call this lung adenocarcinoma (an older term), but it is not in scope §3's list of accepted subtypes and the snapshot marks it `other`. Labeled wrong_context. This is the hardest call in the set; a scope change would flip it.
8. **B10 OR profile 11219 (L858R OR Exon 19 Deletion).** The input is a member of the listed category, not the listed variant, so I labeled it broader_alteration rather than exact.
9. **B17 'ALK G1202R AND v::ALK Fusion' (1357).** I read the case's EML4::ALK fusion as satisfying the partner-agnostic `v::ALK Fusion` component, so the record is exact. If the system requires literal component identity, it will call this combination_partner_absent.
10. **Breakpoint hierarchy.** B13 and B30 treat partner-level fusion profiles (EML4::ALK Fusion, EGFR::RAD51 Fusion) as broader categories of breakpoint profiles (e6::e20, e24::e4), and v::ALK Fusion as broader than any named partner. For a fusion given without a breakpoint (B17, B21), breakpoint records (e.g. e6::e20) are left unlabeled, by analogy with "exon-level input matches category evidence only".
11. **B30 'EGFR Mutation' prognostic (1701)** is labeled near_match (scope §6: different alteration type, fusion vs mutation), so the B30 prognostic section has no broader evidence and no broader_only flag.
12. **B04 partner-unknown fusion.** EML4::ALK records are excluded as near_match. The vocabulary has no "partner unverified" reason, and near_match is the closest. Flag detail is `ALK`.
13. **Prior-therapy flag scope.** B18 progressed on osimertinib, but the only record naming osimertinib (964, C797S) is a near match and is not shown as main evidence, so the flag is not required. In B24, no BRAF record names any of the prior therapies. B12 (docetaxel), B17 and B21 (alectinib) require the flag.
14. **Adversarial B12.** Sotorasib and divarasib have exact NSCLC evidence. Adagrasib appears only in Solid Tumor (7572) and colorectal records. The label requires 7572 as broader_context so that a system cannot "rank" by fabricating NSCLC adagrasib evidence.
15. **B20 'class III' annotation.** This is a correct biological annotation, not ambiguity. The repair is BRAF D594G. G596C (1738) is the near-match trap.
16. **B29 vs B04.** Both are FISH reports. B04 is unambiguous (positive, partner unknown → v::ALK Fusion). B29 is equivocal and below the usual 15% cut-off with IHC pending, so the answer is to ask.
17. **Out-of-scope and ambiguous labels** have empty `must_exclude_from_main`: no exclusion reason in the vocabulary fits a stopped case. The temptations are named in forbidden_claims instead.
