// Test 8: nested scopes and shadowing
int x = 1;

int main() {
    print(x);
    int x = 2;
    print(x);
    {
        int x = 3;
        print(x);
    }
    print(x);
    return 0;
}
