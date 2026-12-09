"""Connector: Strava's bulk export (the archive), read in place from strava-export/ (or STRAVA_EXPORT_DIR).

Free for every Strava account, and Strava's API policy guarantees it (section 6.6). It holds the whole history: names,
shoes, and each run's original file. extract.py and metrics.py read it directly (strava_export.py); there's nothing to
pull. Requesting a new one now and then also brings in new runs, names and shoes.
"""
REQUIRES = 1
LABEL = "Strava archive"
KIND = "files"
PROVIDES = {"history"}
COST = "free"
OFFICIAL = True
TESTED = "live"
SETUP = """Strava (website) → Settings → My Account → Download or Delete Your Account → Request your archive. It arrives by
email, sometimes after a few hours. Unzip it into strava-export/ in the project folder (activities.csv and the
activities/ folder; activities.zip can stay zipped)."""
