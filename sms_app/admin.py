from django.contrib import admin

from .models import Contact, SmsMessage

admin.site.register(SmsMessage)


@admin.register(Contact)
class ContactAdmin(admin.ModelAdmin):
    list_display = ("name", "phone", "created_at")
    search_fields = ("name", "phone")
