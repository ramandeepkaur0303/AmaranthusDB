from django.db import models


class Amplicon(models.Model):
    run = models.CharField(max_length=100, primary_key=True)
    host = models.CharField(max_length=255, blank=True, default="")
    classification = models.TextField(blank=True, default="")
    assay_type = models.CharField(max_length=255, blank=True, default="")
    platform = models.CharField(max_length=255, blank=True, default="")
    instrument = models.CharField(max_length=255, blank=True, default="")
    collection_date = models.CharField(max_length=100, blank=True, default="")
    geo_loc_name_country = models.CharField(max_length=255, blank=True, default="")
    lat_lon = models.CharField(max_length=255, blank=True, default="")
    env_broad_scale = models.CharField(max_length=255, blank=True, default="")
    env_local_scale = models.CharField(max_length=255, blank=True, default="")

    class Meta:
        managed = False
        db_table = "amplicon_amplicon"

    def __str__(self):
        return self.run

