from django.contrib import admin
from logs.models import GameLog

# Register your models here.
@admin.register(GameLog)
class GameLogAdmin(admin.ModelAdmin):
    list_display = ['rating', 'review', 'user', 'status', 'created_at']