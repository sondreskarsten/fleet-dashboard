"""Refresh fleet dashboard data from GCS fleet_panel.parquet."""
import os, json, tempfile
from datetime import date

import duckdb
import pyarrow.parquet as pq
from pyarrow import fs as pafs
from google.oauth2 import service_account
from google.auth.transport.requests import Request

BUCKET = "sondre_brreg_data"
PANEL_PATH = f"{BUCKET}/ais/gold/fleet_panel.parquet"
DNB = "('984851006','816521432','920953743','858043042','985621551','914782007')"


def get_gcs_fs():
    key_json = os.environ.get("GCP_SA_KEY")
    if not key_json:
        raise RuntimeError("GCP_SA_KEY secret not set")
    with tempfile.NamedTemporaryFile(mode="w", suffix=".json", delete=False) as f:
        f.write(key_json)
        key_path = f.name
    creds = service_account.Credentials.from_service_account_file(
        key_path, scopes=["https://www.googleapis.com/auth/cloud-platform"])
    creds.refresh(Request())
    return pafs.GcsFileSystem(access_token=creds.token, credential_token_expiration=creds.expiry)


def main():
    fs = get_gcs_fs()
    t = pq.read_table(fs.open_input_file(PANEL_PATH))
    local = "/tmp/fleet_panel.parquet"
    pq.write_table(t, local)
    print(f"downloaded fleet_panel: {t.num_rows:,} rows")

    con = duckdb.connect()
    con.execute(f"CREATE TABLE fp AS SELECT * FROM read_parquet('{local}')")

    kpis = con.execute(f"""
        SELECT
          (SELECT count(DISTINCT fartoy_id) FROM fp) AS total_vessels,
          (SELECT count(DISTINCT orgnr) FROM fp WHERE orgnr IS NOT NULL) AS with_orgnr,
          (SELECT count(*) FROM fp WHERE revenue_knok IS NOT NULL) AS with_fin,
          (SELECT count(DISTINCT vessel_name) FROM fp WHERE live_lat IS NOT NULL AND orgnr IS NOT NULL) AS live,
          (SELECT count(DISTINCT fartoy_id) FROM fp WHERE year=2024 AND bank_segment LIKE 'DNB%') AS dnb_vessels,
          (SELECT round(sum(COALESCE(dnb_belop,0))/1e9,0) FROM fp WHERE year=2024 AND bank_segment LIKE 'DNB%') AS dnb_bnok
    """).df().to_dict("records")[0]

    trends = con.execute("""
        SELECT year, count(DISTINCT fartoy_id) AS vessels,
          round(sum(catch_tonnes),0) AS tonnes,
          round(sum(catch_value_knok)/1000,0) AS value_mnok,
          round(avg(catch_tonnes),0) AS avg_tonnes,
          round(avg(landing_days),0) AS avg_days,
          round(avg(ais_days),0) AS avg_das,
          round(avg(net_income_knok),0) AS avg_ni
        FROM fp WHERE orgnr IS NOT NULL GROUP BY year ORDER BY year
    """).df().to_dict("records")

    bank = con.execute(f"""
        SELECT COALESCE(bank_segment,'No løsøre') AS segment,
          count(DISTINCT fartoy_id) AS vessels,
          round(sum(catch_tonnes),0) AS tonnes,
          round(avg(catch_tonnes),0) AS avg_tonnes,
          round(avg(revenue_knok),0) AS avg_rev,
          round(avg(net_income_knok),0) AS avg_ni,
          round(sum(COALESCE(dnb_belop,0))/1e6,0) AS dnb_lien_m
        FROM fp WHERE year=2024 AND orgnr IS NOT NULL GROUP BY 1 ORDER BY tonnes DESC
    """).df().to_dict("records")

    dnb_top = con.execute(f"""
        SELECT vessel_name, orgnr, length_group, gear_type,
          catch_tonnes, round(catch_value_knok,0) AS value_knok,
          round(revenue_knok,0) AS rev, round(net_income_knok,0) AS ni,
          round(COALESCE(dnb_belop,0)/1e6,0) AS dnb_lien_m,
          COALESCE(n_liens,0) AS liens, ais_days,
          round(live_lat,2) AS lat, round(live_lon,2) AS lon
        FROM fp WHERE year=2024 AND bank_segment LIKE 'DNB%'
        ORDER BY catch_tonnes DESC LIMIT 20
    """).df().to_dict("records")

    gear = con.execute("""
        SELECT gear_type, count(DISTINCT fartoy_id) AS vessels,
          round(sum(catch_tonnes),0) AS tonnes,
          round(100.0*sum(catch_tonnes)/sum(sum(catch_tonnes)) OVER(),1) AS pct
        FROM fp WHERE year=2024 AND orgnr IS NOT NULL GROUP BY 1 ORDER BY tonnes DESC
    """).df().to_dict("records")

    data = {
        "kpis": kpis,
        "trends": trends,
        "bank": bank,
        "dnb_top": dnb_top,
        "gear": gear,
        "updated": date.today().isoformat(),
    }

    with open("data.json", "w") as f:
        json.dump(data, f, indent=2, default=str)
    print(f"wrote data.json ({len(json.dumps(data)):,} bytes)")


if __name__ == "__main__":
    main()
