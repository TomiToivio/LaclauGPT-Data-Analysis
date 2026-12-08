# Finnish and EU political-science resource index

Public index for the enrichment resources proposed in #785. This file is the register the issue asks for:
**provider, version or snapshot date, licence and access conditions, geographic and language coverage, unit,
and identifiers before import.** Values are recorded only where they were verified; everything else is
explicitly marked, because a guessed licence is worse than a blank one.

**Verification rule.** A resource is not "available" because a URL appears here. Each row records the last
measured reachability from NooPunk (`2026-12-08`), and a resource that could not be reached is recorded as
unreachable — with the failure, not a substitute claim.

## Reachability, measured 2026-12-08

Method: `curl -L` with a browser user agent, 25 s timeout, from the NooPunk host; DOIs checked against the
Crossref API rather than the publisher page.

| result | count | resources |
|---|---|---|
| 200 | 30 | all remaining links in #785 and this file |
| 202 | 1 | EUR-Lex (accepted, normal for that service) |
| 403 to curl, DOI verified via Crossref | 2 | Hyvönen et al. 2024; Döring & Regel 2019 |
| **broken** | 1 | `partyfacts.org` — TLS handshake fails (`tlsv1 alert internal error`); HTTP redirects to `partyfacts.herokuapp.com`, which answers **200** |
| **unreachable** | 1 | `manifesto-project.wzb.eu` — DNS resolves to `193.174.6.31`, TCP 80 **and** 443 both time out |

### Two defects this found

1. **Party Facts has moved.** The canonical host in #785 no longer negotiates TLS; the service lives at the
   `herokuapp.com` host its HTTP redirect points to, which answers 200. Any importer using the recorded URL
   will fail at the TLS layer. Record the redirect target, and re-check before a bulk import — a Heroku host
   is not a stable citation.
2. **The Manifesto Project is unreachable from this network.** Both ports time out while DNS resolves. This
   may be a source-side block, a network path, or an outage; **do not record it as dead**. If a ManifestoBERTa
   pilot is planned, resolve reachability first, because the model card and the corpus both sit on that host.

## Register

Columns that matter for a defensible join are `unit` and `identifiers`; columns that matter for
redistribution are `licence` and `coverage`. `—` means not verified here, which is a task at import, not a
claim that the field is empty in the source.

| Resource | Unit | Identifiers to retain | Licence / access | Status |
|---|---|---|---|---|
| [Eduskunta open data](https://avoindata.eduskunta.fi/) | Parliamentary documents, speeches, speakers, careers | Original document ID; speaker URI | — verify at import | 200 |
| [ParliamentSampo](https://seco.cs.aalto.fi/projects/semparl/en/) | Linked-data parliamentary corpus | Speaker and speech URIs | Paper is CC-BY 4.0 (Crossref licence field); dataset terms separate — verify | 200 |
| [POHTIVA](https://www.fsd.tuni.fi/pohtiva/) | Party programmes | Party, programme type, year | — verify | 200 |
| [Finnish Election Study](https://www.vaalitutkimus.fi/en/) / [Aila](https://services.fsd.tuni.fi/) | Survey instruments, variables, weights | Study number, variable, wave | — verify; individual responses are not for entity linking | 200 |
| [StatFin](https://stat.fi/en/services/statistical-data-services/statistical-databases/statfin) | Elections, turnout, constituencies, socioeconomic series | Table ID, dimension codes, vintage | — verify | 200 |
| [Election results](https://tulospalvelu.vaalit.fi/) | Official results by constituency | Election type, year, boundary vintage | — verify | 200 |
| [European Parliament Open Data](https://data.europarl.europa.eu/) | MEPs, activities, documents | MEP ID, document ID, CELEX where applicable | — verify | 200 |
| [EUR-Lex](https://eur-lex.europa.eu/) | EU legal texts | CELEX | — verify | 202 |
| [ParlaMint](https://www.clarin.eu/parlamint) | Comparable annotated proceedings | Speech ID, speaker ID, corpus release | — verify per release and country | 200 |
| [Party Facts](https://partyfacts.herokuapp.com/) | Party crosswalks | `partyfacts_id` and source-specific IDs | — verify | **200 at redirect target only** |
| [ParlGov](https://www.parlgov.org/) | Parties, elections, cabinets | `party_id`, `election_id`, `cabinet_id` | — verify | 200 |
| [CHES](https://www.chesdata.eu/) | Expert party-position estimates by wave | Party, wave | — verify; wave-level only, never a speaker label | 200 |
| [Manifesto Project](https://manifesto-project.wzb.eu/) | Party manifestos, coded statements | Handbook version, category ID, corpus release, statement ID | — verify | **unreachable** |
| [Comparative Agendas Project](https://www.comparativeagendas.net/datasets_codebooks) | Policy attention by topic | CAP major/minor code, codebook version | — verify | 200 |
| [EuroVoc](https://op.europa.eu/en/web/eu-vocabularies/eurovoc) / [YSO](https://finto.fi/yso/en/) | Multilingual subject concepts | Vocabulary URI + language tag | — verify | 200 |
| [Eurostat](https://ec.europa.eu/eurostat/) / [Eurobarometer](https://europa.eu/eurobarometer/) | Statistics, public opinion | Dataset code, period, fieldwork dates, question ID | — verify | 200 |

## Citations, verified against Crossref

Both DOIs cited in #785 resolve and the bibliographic details match:

- Hyvönen, E., Sinikallio, L., Leskinen, P., Drobac, S. et al. (2024). "Publishing and using parliamentary
  Linked Data on the Semantic Web: ParliamentSampo system." *Semantic Web*, 1–23.
  DOI [10.3233/SW-243683](https://doi.org/10.3233/SW-243683).
- Döring, H., & Regel, S. (2019). "Party Facts: A database of political parties worldwide." *Party Politics*
  25(2), 97–109. DOI [10.1177/1354068818820671](https://doi.org/10.1177/1354068818820671).

Both publisher pages return 403 to a command-line client and are fine in a browser; the DOI metadata is the
authoritative check, not the status code.

## Join rules that are easy to get wrong

- **A person is not one row.** Office and party membership are dated; a statement must be joined to the
  office held at the time of the statement, not to the current one.
- **A manifesto is not a programme.** POHTIVA's election manifestos and general programmes are different
  document types; joining them as one series silently mixes genres.
- **A subject descriptor is not a position.** EuroVoc/YSO say what a text is about; CHES and Manifesto codes
  say where a party stands. They are not interchangeable and must not share a column.
- **Wave-level estimates never label an individual.** A CHES score for a party cannot be attached to a
  speaker, a post or a voter.
- **CAP and Manifesto codes stay separate.** Crosswalks between them must be reviewed, not inferred.

## What this file is not

It is not an import script and not an endorsement of redistribution. Access conditions vary by release, and
several of these resources restrict commercial reuse or require registration. The register exists so that
each import starts with the question already asked.
