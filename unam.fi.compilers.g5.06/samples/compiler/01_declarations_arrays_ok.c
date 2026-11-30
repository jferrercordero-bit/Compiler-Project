// Test 1: declarations, arrays, arithmetic and control structures
int limit = 5;

int main() {
    int numbers[5] = {4, 8, 15, 16, 23};
    int sum = 0, i;
    float average;

    for (i = 0; i < limit; i = i + 1) {
        sum = sum + numbers[i];
    }
    average = sum / 5.0;

    if (average > 10.0) {
        printf("sum = %d, average = %.2f (high)\n", sum, average);
    } else {
        printf("sum = %d, average = %.2f (low)\n", sum, average);
    }

    int countdown = 3;
    while (countdown > 0) {
        print(countdown);
        countdown = countdown - 1;
    }
    return 0;
}
