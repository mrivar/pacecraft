"""Connector: a folder of activity files (FIT, GPX, TCX; gzipped, zipped, a watch brand's whole export) in place of a
Strava archive: activity-files/ (or ACTIVITY_FILES_DIR). refresh.py runs import_files.py when there is no Strava
archive, which turns the folder into the archive's table (docs/integrations.md → Without Strava).
"""
REQUIRES = 1
LABEL = "Activity-file folder"
KIND = "files"
PROVIDES = {"history"}
COST = "free"
OFFICIAL = True
TESTED = "live"
SETUP = """Export your history from your watch's app (Garmin Connect → Export Your Data, COROS Training Hub → Export Data,
the Suunto app, Polar Flow…) and put the files, zipped or not, into activity-files/ in the project folder. Runs are
found at the next refresh. Names and shoes don't come with the files."""
