from django.db import models
class Table(models.Model):
    name = models.CharField(max_length=50); capacity = models.IntegerField(default=10)
    zone = models.CharField(max_length=10, default='neutral')  # warm / neutral / draughty
    wheelchair_friendly = models.BooleanField(default=False)
    x = models.IntegerField(default=0); y = models.IntegerField(default=0)
class Party(models.Model):
    name = models.CharField(max_length=100); size = models.IntegerField(default=1)
    is_late = models.BooleanField(default=False); rsvp_time = models.DateTimeField(auto_now_add=True)
    zone_pref = models.CharField(max_length=10, default='any')  # warm / neutral / draughty (cool) / any
    avoid_parties = models.ManyToManyField('self', symmetrical=False, blank=True, related_name='avoided_by')
    accepted = models.BooleanField(default=False)  # family confirmed their table
    rejected = models.CharField(max_length=200, blank=True, default='')  # comma list of table ids they declined
class Guest(models.Model):
    party = models.ForeignKey(Party, on_delete=models.CASCADE, related_name='guests')
    name = models.CharField(max_length=100); age_group = models.CharField(max_length=10, default='adult')
    is_grandparent = models.BooleanField(default=False); needs_wheelchair = models.BooleanField(default=False)
class Constraint(models.Model):
    guest_a = models.ForeignKey(Guest, on_delete=models.CASCADE, related_name='+')
    guest_b = models.ForeignKey(Guest, on_delete=models.CASCADE, related_name='+')
    type = models.CharField(max_length=10, default='separate')  # separate / together
class Assignment(models.Model):
    guest = models.OneToOneField(Guest, on_delete=models.CASCADE)
    table = models.ForeignKey(Table, on_delete=models.CASCADE)
    locked = models.BooleanField(default=False)
    seat = models.IntegerField(null=True, blank=True)