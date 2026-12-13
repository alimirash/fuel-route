from decimal import Decimal

from rest_framework import serializers

WEIGHTS = {"cost": 0.6, "distance": 0.2, "time": 0.2}


class WeightsSerializer(serializers.Serializer):
    cost = serializers.FloatField(min_value=0, max_value=1)
    distance = serializers.FloatField(min_value=0, max_value=1)
    time = serializers.FloatField(min_value=0, max_value=1)

    def validate(self, attrs):
        if abs(sum(attrs.values()) - 1) > 1e-6:
            raise serializers.ValidationError("Weights must sum to 1.")
        return attrs


class RouteRequestSerializer(serializers.Serializer):
    start = serializers.CharField(max_length=100)
    finish = serializers.CharField(max_length=100)
    initial_fuel = serializers.DecimalField(
        max_digits=5, decimal_places=2, min_value=Decimal(0), max_value=Decimal(50),
        default=Decimal(50),
    )
    weights = WeightsSerializer(default=lambda: dict(WEIGHTS))
