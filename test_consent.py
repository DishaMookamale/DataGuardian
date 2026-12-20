from consent import *

initialize_consent()

record_consent(
    "user_402",
    "marketing_sms",
    "granted"
)

print("Consent:", check_consent(
    "user_402", "marketing_sms"
))

record_consent(
    "user_402",
    "marketing_sms",
    "withdrawn"
)

print("After withdrawal:", check_consent(
    "user_402", "marketing_sms"
))

print("History:", get_consents("user_402"))