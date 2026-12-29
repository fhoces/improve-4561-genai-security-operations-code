The records of the paper are internal Microsoft data and are not public. Nothing was obtained. The code expects two
CSV files in one folder; column names can be changed in code/settings.json ("columns_orgs", "columns_incidents").

orgs.csv, one row per organisation
  org_id               identifier, unique
  org_segment          "organization segment" (named in section 2.1, not defined)
  strategic_category   "strategic category" (named in section 2.1, not defined)
  industry, country    organisation metadata (section 2)
  seats_<product>      available seats (licenses) of each product of Box 1; blank = not licensed
                       products: mde, mdi, mdca, mdo, dlp, sentinel, app_governance, entra_id, defender_xdr
  copilot_first_use    timestamp of the first Copilot consumption (ISO 8601, UTC); blank for non-adopters
  copilot_executions   number of Copilot executions in the data window; blank or 0 for non-adopters

incidents.csv, one row per incident
  incident_id, org_id
  opened_by_analyst    timestamp the incident was first opened by an analyst
  resolved             timestamp it was marked resolved; blank when unresolved
  high_severity        0/1
  n_alerts             number of alerts aggregated in the incident
  src_<product>        0/1, the product (Box 1) triggered alerts of the incident

Made-up files of this shape: python3 test/make_fake.py <folder> (see test/).
