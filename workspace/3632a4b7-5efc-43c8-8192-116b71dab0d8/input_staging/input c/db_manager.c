#include <stdio.h>
#include <string.h>
#include <stdlib.h>

typedef struct {
    int connection_open;
    char *users[2];
    char *status[2];
} DatabaseManager;

DatabaseManager* init_db() {
    DatabaseManager* db = malloc(sizeof(DatabaseManager));
    db->connection_open = 0;
    db->users[0] = "admin";
    db->status[0] = "active";
    db->users[1] = "guest";
    db->status[1] = "inactive";
    return db;
}

char* open_connection(DatabaseManager* db) {
    db->connection_open = 1;
    return "Connection Success";
}

char* get_user_status(DatabaseManager* db, const char* username) {
    if (!db->connection_open) {
        printf("RuntimeError: Connection not open\n");
        exit(1);
    }
    for (int i = 0; i < 2; i++) {
        if (strcmp(db->users[i], username) == 0) {
            return db->status[i];
        }
    }
    // Simulate Python KeyError
    printf("KeyError: '%s'\n", username);
    exit(1);
}

void deactivate_user(DatabaseManager* db, const char* username) {
    for (int i = 0; i < 2; i++) {
        if (strcmp(db->users[i], username) == 0) {
            db->status[i] = "inactive";
            return;
        }
    }
    // Simulate Python KeyError
    printf("KeyError: '%s'\n", username);
    exit(1);
}

void close_connection(DatabaseManager* db) {
    db->connection_open = 0;
}

int main() {
    DatabaseManager* db = init_db();
    printf("%s\n", open_connection(db));

    // This will work
    printf("admin status: %s\n", get_user_status(db, "admin"));

    // This will trigger KeyError like Python
    printf("nonexistent status: %s\n", get_user_status(db, "nonexistent"));

    free(db);
    return 0;
}