// Test 3: every feature of the language working together
int calls = 0;

int factorial(int n) {
    calls = calls + 1;
    if (n <= 1) {
        return 1;
    }
    return n * factorial(n - 1);
}

bool is_even(int n) {
    return n % 2 == 0;
}

char grade(float score) {
    if (score >= 9.0) {
        return 'A';
    } else if (score >= 7.0) {
        return 'B';
    }
    return 'C';
}

void show_matrix() {
    int m[2][3] = {{1, 2, 3}, {4, 5, 6}};
    int r, c;
    for (r = 0; r < 2; r = r + 1) {
        for (c = 0; c < 3; c = c + 1) {
            printf("%d ", m[r][c] * 2);
        }
        printf("\n");
    }
}

int main() {
    int i;
    int evens = 0;
    float scores[3] = {9.5, 7.25, 5.0};

    for (i = 1; i <= 10; i = i + 1) {
        if (!is_even(i)) {
            continue;
        }
        evens = evens + 1;
        if (evens == 4) {
            break;
        }
    }
    printf("evens counted: %d\n", evens);
    printf("5! = %d after %d calls\n", factorial(5), calls);

    for (i = 0; i < 3; i = i + 1) {
        printf("score %.2f -> grade %c\n", scores[i], grade(scores[i]));
    }

    int option = 2;
    switch (option) {
        case 1:
            print(100);
            break;
        case 2:
            print(200);
        case 3:
            print(300);
            break;
        default:
            print(0);
    }

    show_matrix();
    bool ok = calls > 3 && evens == 4 || false;
    printf("all checks passed: %b\n", ok);
    return 0;
}
