from typing import ClassVar

from django.contrib.auth.base_user import AbstractBaseUser, BaseUserManager
from django.db import models


class DriverManager(BaseUserManager["Driver"]):
    """Creates drivers with a hashed PIN."""

    def create_driver(self, truck_number: str, name: str, pin: str) -> Driver:
        driver = self.model(truck_number=truck_number, name=name)
        # set_password runs Django's password hasher, so only a salted hash of the PIN is stored.
        driver.set_password(pin)
        driver.save(using=self._db)
        return driver


class Driver(AbstractBaseUser):
    """A truck driver. The truck number identifies the account; the PIN is its password."""

    truck_number = models.CharField(max_length=20, unique=True)
    name = models.CharField(max_length=100)

    USERNAME_FIELD = "truck_number"
    REQUIRED_FIELDS: ClassVar[list[str]] = ["name"]

    objects = DriverManager()

    def __str__(self) -> str:
        return f"{self.name} ({self.truck_number})"
