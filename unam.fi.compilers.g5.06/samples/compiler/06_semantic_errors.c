// Test 6: one semantic error per line, the SDT reports all of them
int twice(int x) {
    return x * 2;
}

void hello() {
    print(1);
}

int main() {
    int a = 3.5;
    float f = undefined + 1;
    int a = 2;
    char c = 'a' + 1;
    int v[3] = {1, 2, 3, 4};
    v[5] = 1;
    int r = twice(1, 2);
    int h = hello();
    break;
    printf("%d %d\n", a);
    return 2.5;
}
