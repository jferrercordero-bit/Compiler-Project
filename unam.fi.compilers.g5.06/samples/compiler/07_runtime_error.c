// Test 7: compiles, but fails while running (division by zero)
int divide(int a, int b) {
    return a / b;
}

int main() {
    int i;
    for (i = 3; i >= 0; i = i - 1) {
        print(divide(12, i));
    }
    return 0;
}
