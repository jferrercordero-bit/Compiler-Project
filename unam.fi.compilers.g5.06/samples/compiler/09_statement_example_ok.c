// Test 9: the reading example of the assignment statement, with a main to run it
int function(int a){
    return a = a+1;
}

int main() {
    int x = 4, y, v[2];
    y = function(x);
    x = v[1] = y * 2;
    printf("function(4) = %d, x = %d, v[1] = %d\n", y, x, v[1]);
    return 0;
}
