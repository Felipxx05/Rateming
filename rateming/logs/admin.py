from django.contrib import admin
from logs.models import GameLog, Comment

# Register your models here.
@admin.register(GameLog)
class GameLogAdmin(admin.ModelAdmin):
    list_display = ['rating', 'review', 'game', 'user', 'status', 'created_at']

admin.site.register(Comment)