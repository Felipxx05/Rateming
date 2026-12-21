from django.db import models

# Create your models here.
class Game(models.Model):
    external_id = models.IntegerField(unique=True)
    slug = models.SlugField(max_length=255, unique=True, null=True, blank=True)
    title = models.CharField(max_length=255)
    background_image = models.URLField(blank=True)
    released = models.DateField(null=True, blank=True)
    metacritic = models.PositiveSmallIntegerField(null=True, blank=True)
    genres = models.JSONField(default=list, blank=True)
    platforms = models.JSONField(default=list, blank=True)
    
    def __str__(self):
        return self.title
    
