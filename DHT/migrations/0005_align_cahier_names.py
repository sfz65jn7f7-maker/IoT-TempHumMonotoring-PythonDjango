from django.db import migrations, models


class Migration(migrations.Migration):

    dependencies = [
        ('DHT', '0004_incident_alter_dht11_temp_operateur'),
    ]

    operations = [
        migrations.RenameField(model_name='dht11', old_name='date', new_name='dt'),
        migrations.AlterField(
            model_name='dht11',
            name='dt',
            field=models.DateTimeField(auto_now_add=True),
        ),
        migrations.RenameField(model_name='incident', old_name='debut', new_name='start_at'),
        migrations.RenameField(model_name='incident', old_name='fin', new_name='end_at'),
        migrations.RenameField(model_name='incident', old_name='en_cours', new_name='is_open'),
        migrations.RenameField(model_name='incident', old_name='ack1', new_name='op1_ack'),
        migrations.RenameField(model_name='incident', old_name='ack2', new_name='op2_ack'),
        migrations.RenameField(model_name='incident', old_name='ack3', new_name='op3_ack'),
        migrations.RenameField(model_name='incident', old_name='message1', new_name='op1_comment'),
        migrations.RenameField(model_name='incident', old_name='message2', new_name='op2_comment'),
        migrations.RenameField(model_name='incident', old_name='message3', new_name='op3_comment'),
        migrations.RenameField(model_name='incident', old_name='temperature_max', new_name='max_temp'),
        migrations.AlterField(model_name='incident', name='max_temp', field=models.FloatField(default=0)),
        migrations.RemoveField(model_name='incident', name='temperature_min'),
        migrations.RemoveField(model_name='incident', name='duree'),
        migrations.AddField(model_name='incident', name='counter', field=models.IntegerField(default=0)),
        migrations.AddField(model_name='incident', name='op1_saved_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='incident', name='op2_saved_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AddField(model_name='incident', name='op3_saved_at', field=models.DateTimeField(blank=True, null=True)),
        migrations.AlterField(model_name='incident', name='start_at', field=models.DateTimeField(auto_now_add=True)),
    ]
