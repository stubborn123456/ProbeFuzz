"""
parser_demo.py — 演示目标程序

读取一行标准输入，格式为: parse --limit <integer>
正常输入: parse --limit 0 / 1 / 10
故意缺陷: limit > 2147483647 时抛出未处理 OverflowError

注意：该错误为课程演示故意设计，不宣称为真实第三方软件漏洞。
"""
import sys


def main():
    line = sys.stdin.readline().strip()
    parts = line.split()

    if len(parts) != 3 or parts[0] != "parse" or parts[1] != "--limit":
        print(f"Usage: parse --limit <integer>", file=sys.stderr)
        sys.exit(1)

    try:
        limit = int(parts[2])
    except ValueError:
        print(f"Error: '{parts[2]}' is not a valid integer", file=sys.stderr)
        sys.exit(1)

    # 故意引入的演示缺陷：超出 32 位有符号整数范围时触发 OverflowError
    # 注意：该错误为课程演示故意设计，不宣称为真实第三方软件漏洞。
    if limit > 2147483647 or limit < -2147483648:
        raise OverflowError(
            f"limit {limit} out of INT32 range [-2147483648, 2147483647]"
        )

    if limit < 0:
        print(f"Warning: negative limit {limit}, treating as 0")
        limit = 0

    print(f"Parsing with limit={limit}")
    for i in range(min(limit, 5)):
        print(f"  item {i}")
    print("Done.")


if __name__ == "__main__":
    main()
