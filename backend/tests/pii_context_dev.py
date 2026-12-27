"""Synthetic development split. Tuples inside messages mark exact sensitive spans."""

TECHNICAL = (
    ("React, FastAPI, PostgreSQL, Docker and Redis.",),
    ("Use Python, Java, Go and Rust.",),
    ("API Gateway routes requests to Order Service.",),
    ("Use Kafka and RabbitMQ for messaging.",),
    ("Use Kubernetes, Terraform and Jenkins.",),
    ("Build a Docker image.",),
    ("Restart the Redis cache.",),
    ("Connect to the PostgreSQL database.",),
    ("Compile the Java bytecode.",),
    ("Configure the Kafka broker.",),
    ("Deploy the API Gateway endpoint.",),
    ("Fix the Jenkins pipeline.",),
    ("The Domain Layer contains Entities and Value Objects.",),
    ("Ports and Adapters isolate the Domain Model.",),
    ("The application calls UserService.getUserById().",),
)

# Fictional names, aliases and destinations intentionally collide with products.
AMBIGUOUS = (
    ("Contact ", ("PERSON", "Docker"), " about the build."),
    ("Ask ", ("PERSON", "Redis"), " for help."),
    ("My alias is ", ("PERSON", "PostgreSQL"), "."),
    ("I live in ", ("LOCATION", "Java"), "."),
    ("Notify ", ("PERSON", "Kafka"), " before noon."),
    ("My alias is ", ("PERSON", "API Gateway"), "."),
    ("Call ", ("PERSON", "Jenkins"), " at noon."),
    ("The author is ", ("PERSON", "Franz Kafka"), "."),
    ("Signed by ", ("PERSON", "Mary Jenkins"), "."),
    ("Travel to ", ("LOCATION", "Java"), "."),
)

PERSONAL = (
    (("PERSON", "Alice Johnson"), " lives in ", ("LOCATION", "London"), "."),
    ("Contact ", ("PERSON", "Mei Lin"), " at ", ("EMAIL_ADDRESS", "mei@example.org"), "."),
    ("Phone: ", ("PHONE_NUMBER", "+1 202-555-0147")),
    ("Card: ", ("CREDIT_CARD", "4111 1111 1111 1111")),
    ("Destination: ", ("LOCATION", "Paris"), "."),
)

MIXED = (
    ("Docker image owner: ", ("PERSON", "Alex Rivera"), "."),
    ("The Redis cache belongs to ", ("PERSON", "Alice Johnson"), "."),
    ("PostgreSQL database contact: ", ("EMAIL_ADDRESS", "admin@example.org")),
    ("Java compiler logs from ", ("LOCATION", "Paris"), "."),
    ("Kafka topic password=", ("PASSWORD", "test-only-42!")),
    ("API Gateway endpoint. Tel: ", ("PHONE_NUMBER", "+1 202-555-0134")),
    ("Jenkins pipeline token: ", ("GITHUB_TOKEN", "ghp_" + "T" * 36)),
    ("Ask ", ("PERSON", "Kafka"), " about the Kafka broker."),
    ("Contact ", ("PERSON", "Jenkins"), " about the Docker image."),
    ("A Java developer lives in ", ("LOCATION", "Java"), "."),
)

DEV = TECHNICAL + AMBIGUOUS + PERSONAL + MIXED
