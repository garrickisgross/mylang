import unittest
from unittest import TestCase

from lexer.lexer import Lexer
from lexer.tokens import Token, TokenKind


class TestLexer(TestCase):
    def tokenize(self, source: str) -> list[Token]:
        return Lexer(source).tokenize()

    def test_empty_source_only_returns_eof(self):
        self.assertEqual(
            self.tokenize(""),
            [Token(TokenKind.EOF, "")],
        )

    def test_whitespace_only_source_returns_one_eof_and_tracks_lines(self):
        lexer = Lexer(" \t\n \n")

        tokens = lexer.tokenize()

        self.assertEqual(tokens, [Token(TokenKind.EOF, "")])
        self.assertEqual(sum(token.kind == TokenKind.EOF for token in tokens), 1)
        self.assertEqual(lexer.line, 3)

    def test_peek_returns_current_character_without_advancing(self):
        lexer = Lexer("ab")

        self.assertEqual(lexer.peek(), "a")
        self.assertEqual(lexer.current, 0)

    def test_peek_returns_empty_string_at_eof_without_advancing(self):
        lexer = Lexer("")

        self.assertEqual(lexer.peek(), "")
        self.assertEqual(lexer.current, 0)

    def test_peek_next_returns_next_character_without_advancing(self):
        lexer = Lexer("ab")

        self.assertEqual(lexer.peek_next(), "b")
        self.assertEqual(lexer.current, 0)

    def test_peek_next_returns_empty_string_at_last_character_and_eof(self):
        lexer = Lexer("a")

        self.assertEqual(lexer.peek_next(), "")
        self.assertEqual(lexer.current, 0)

        lexer.current = 1
        self.assertEqual(lexer.peek_next(), "")
        self.assertEqual(lexer.current, 1)

    def test_advance_returns_character_and_increments_cursor(self):
        lexer = Lexer("ab")

        self.assertEqual(lexer.advance(), "a")
        self.assertEqual(lexer.current, 1)

    def test_advance_at_eof_returns_empty_string_without_advancing(self):
        lexer = Lexer("")

        self.assertEqual(lexer.advance(), "")
        self.assertEqual(lexer.current, 0)

    def test_is_at_end_tracks_source_boundaries(self):
        lexer = Lexer("a")

        self.assertFalse(lexer.is_at_end())
        lexer.advance()
        self.assertTrue(lexer.is_at_end())

    def test_keywords_are_tokenized_by_value(self):
        tokens = self.tokenize("fn return int none")

        self.assertEqual(
            tokens,
            [
                Token(TokenKind.FN, "fn"),
                Token(TokenKind.RET, "return"),
                Token(TokenKind.INT, "int"),
                Token(TokenKind.NONE, "none"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_none_keyword_is_lowercase_and_case_sensitive(self):
        self.assertEqual(
            self.tokenize("none None"),
            [
                Token(TokenKind.NONE, "none"),
                Token(TokenKind.IDENTIFIER, "None"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_identifiers_allow_letters_digits_and_underscores(self):
        tokens = self.tokenize("_name name2 CamelCase")

        self.assertEqual(
            tokens,
            [
                Token(TokenKind.IDENTIFIER, "_name"),
                Token(TokenKind.IDENTIFIER, "name2"),
                Token(TokenKind.IDENTIFIER, "CamelCase"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_keyword_prefixes_and_suffixes_are_identifiers(self):
        tokens = self.tokenize(
            "fnx xfn function returnValue myreturn int_value xint none2 xnone"
        )

        self.assertEqual(
            tokens,
            [
                Token(TokenKind.IDENTIFIER, "fnx"),
                Token(TokenKind.IDENTIFIER, "xfn"),
                Token(TokenKind.IDENTIFIER, "function"),
                Token(TokenKind.IDENTIFIER, "returnValue"),
                Token(TokenKind.IDENTIFIER, "myreturn"),
                Token(TokenKind.IDENTIFIER, "int_value"),
                Token(TokenKind.IDENTIFIER, "xint"),
                Token(TokenKind.IDENTIFIER, "none2"),
                Token(TokenKind.IDENTIFIER, "xnone"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_keyword_recognition_is_case_sensitive(self):
        self.assertEqual(
            self.tokenize("fn Fn FN"),
            [
                Token(TokenKind.FN, "fn"),
                Token(TokenKind.IDENTIFIER, "Fn"),
                Token(TokenKind.IDENTIFIER, "FN"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_adjacent_tokens_are_recognized_without_whitespace(self):
        self.assertEqual(
            self.tokenize("fn main()->int{return x+20}"),
            [
                Token(TokenKind.FN, "fn"),
                Token(TokenKind.IDENTIFIER, "main"),
                Token(TokenKind.LPAREN, "("),
                Token(TokenKind.RPAREN, ")"),
                Token(TokenKind.ARROW, "->"),
                Token(TokenKind.INT, "int"),
                Token(TokenKind.LBRACE, "{"),
                Token(TokenKind.RET, "return"),
                Token(TokenKind.IDENTIFIER, "x"),
                Token(TokenKind.PLUS, "+"),
                Token(TokenKind.NUMBER, "20"),
                Token(TokenKind.RBRACE, "}"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_numbers_are_tokenized_together(self):
        tokens = self.tokenize("0 123 999")

        self.assertEqual(
            tokens,
            [
                Token(TokenKind.NUMBER, "0"),
                Token(TokenKind.NUMBER, "123"),
                Token(TokenKind.NUMBER, "999"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_operators_identifiers_and_numbers_can_immediately_precede_eof(self):
        cases = (
            ("name", Token(TokenKind.IDENTIFIER, "name")),
            ("42", Token(TokenKind.NUMBER, "42")),
            ("+", Token(TokenKind.PLUS, "+")),
        )

        for source, last_token in cases:
            with self.subTest(source=source):
                self.assertEqual(
                    self.tokenize(source),
                    [last_token, Token(TokenKind.EOF, "")],
                )

    def test_operators_are_tokenized(self):
        tokens = self.tokenize("+ - -> = * /")

        self.assertEqual(
            tokens,
            [
                Token(TokenKind.PLUS, "+"),
                Token(TokenKind.MINUS, "-"),
                Token(TokenKind.ARROW, "->"),
                Token(TokenKind.EQUAL, "="),
                Token(TokenKind.STAR, "*"),
                Token(TokenKind.SLASH, "/"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_minus_and_arrow_are_distinguished(self):
        self.assertEqual(
            self.tokenize("-->"),
            [
                Token(TokenKind.MINUS, "-"),
                Token(TokenKind.ARROW, "->"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_delimiters_are_tokenized(self):
        tokens = self.tokenize("( ) { } ,")

        self.assertEqual(
            tokens,
            [
                Token(TokenKind.LPAREN, "("),
                Token(TokenKind.RPAREN, ")"),
                Token(TokenKind.LBRACE, "{"),
                Token(TokenKind.RBRACE, "}"),
                Token(TokenKind.COMMA, ","),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_tokenize_appends_exactly_one_eof_token(self):
        tokens = self.tokenize("a")

        self.assertEqual(tokens[-1], Token(TokenKind.EOF, ""))
        self.assertEqual(sum(token.kind == TokenKind.EOF for token in tokens), 1)

    def test_complete_function_is_tokenized(self):
        source = "fn main() -> int {\nint x = 20\nreturn x + y\n}"

        self.assertEqual(
            self.tokenize(source),
            [
                Token(TokenKind.FN, "fn"),
                Token(TokenKind.IDENTIFIER, "main"),
                Token(TokenKind.LPAREN, "("),
                Token(TokenKind.RPAREN, ")"),
                Token(TokenKind.ARROW, "->"),
                Token(TokenKind.INT, "int"),
                Token(TokenKind.LBRACE, "{"),
                Token(TokenKind.INT, "int"),
                Token(TokenKind.IDENTIFIER, "x"),
                Token(TokenKind.EQUAL, "="),
                Token(TokenKind.NUMBER, "20"),
                Token(TokenKind.RET, "return"),
                Token(TokenKind.IDENTIFIER, "x"),
                Token(TokenKind.PLUS, "+"),
                Token(TokenKind.IDENTIFIER, "y"),
                Token(TokenKind.RBRACE, "}"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_start_cursor_resets_for_each_token(self):
        self.assertEqual(
            self.tokenize("first second 3"),
            [
                Token(TokenKind.IDENTIFIER, "first"),
                Token(TokenKind.IDENTIFIER, "second"),
                Token(TokenKind.NUMBER, "3"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_lexer_instances_keep_independent_token_lists(self):
        first = Lexer("one")
        second = Lexer("two")

        first_tokens = first.tokenize()
        second_tokens = second.tokenize()

        self.assertIsNot(first.tokens, second.tokens)
        self.assertEqual(
            first_tokens,
            [
                Token(TokenKind.IDENTIFIER, "one"),
                Token(TokenKind.EOF, ""),
            ],
        )
        self.assertEqual(
            second_tokens,
            [
                Token(TokenKind.IDENTIFIER, "two"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_whitespace_is_ignored_and_newlines_advance_line(self):
        lexer = Lexer("fn \t main\n()")

        tokens = lexer.tokenize()

        self.assertEqual(lexer.line, 2)
        self.assertEqual(
            tokens,
            [
                Token(TokenKind.FN, "fn"),
                Token(TokenKind.IDENTIFIER, "main"),
                Token(TokenKind.LPAREN, "("),
                Token(TokenKind.RPAREN, ")"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_line_tracking_counts_multiple_newlines(self):
        lexer = Lexer("\nfn\nreturn\n")

        tokens = lexer.tokenize()

        self.assertEqual(lexer.line, 4)
        self.assertEqual(
            tokens,
            [
                Token(TokenKind.FN, "fn"),
                Token(TokenKind.RET, "return"),
                Token(TokenKind.EOF, ""),
            ],
        )

    def test_match_consumes_matching_character(self):
        lexer = Lexer(">")

        self.assertTrue(lexer.match(">"))
        self.assertEqual(lexer.current, 1)

    def test_match_does_not_consume_nonmatching_character(self):
        lexer = Lexer(">")

        self.assertFalse(lexer.match("="))
        self.assertEqual(lexer.current, 0)
        self.assertEqual(lexer.peek(), ">")

    def test_match_at_eof_fails_without_consuming(self):
        lexer = Lexer("")

        self.assertFalse(lexer.match(">"))
        self.assertEqual(lexer.current, 0)

    def test_lookahead_operations_do_not_modify_cursor_at_eof(self):
        lexer = Lexer("a")
        lexer.advance()
        current = lexer.current

        self.assertEqual(lexer.peek(), "")
        self.assertEqual(lexer.peek_next(), "")
        self.assertEqual(lexer.current, current)

    def test_unexpected_character_raises_value_error(self):
        with self.assertRaisesRegex(ValueError, "Unexpected Character: '@'"):
            Lexer("@").tokenize()

    def test_unexpected_characters_raise_at_beginning_middle_and_end(self):
        for source in ("@a", "a@b", "a@"):
            with self.subTest(source=source):
                with self.assertRaisesRegex(
                    ValueError, "Unexpected Character: '@'"
                ):
                    Lexer(source).tokenize()

    def test_ascii_character_classification_boundaries(self):
        for char in ("a", "z", "A", "Z", "_"):
            with self.subTest(char=char):
                self.assertTrue(Lexer.is_alpha(char))

        for char in ("@", "[", "`", "{", "0"):
            with self.subTest(char=char):
                self.assertFalse(Lexer.is_alpha(char))

        for char in ("0", "9"):
            with self.subTest(char=char):
                self.assertTrue(Lexer.is_digit(char))

        for char in ("/", ":", "a"):
            with self.subTest(char=char):
                self.assertFalse(Lexer.is_digit(char))

    def test_empty_strings_and_unicode_are_outside_identifier_and_digit_ranges(self):
        self.assertFalse(Lexer.is_alpha(""))
        self.assertFalse(Lexer.is_digit(""))
        self.assertFalse(Lexer("").is_alphanumeric(""))

        for char in ("é", "١"):
            with self.subTest(char=char):
                self.assertFalse(Lexer.is_alpha(char))
                self.assertFalse(Lexer.is_digit(char))
                self.assertFalse(Lexer("").is_alphanumeric(char))

    def test_unicode_letters_and_digits_are_rejected_as_source_characters(self):
        for source in ("é", "١"):
            with self.subTest(source=source):
                with self.assertRaisesRegex(
                    ValueError, f"Unexpected Character: {source!r}"
                ):
                    Lexer(source).tokenize()

    def test_identifier_character_classification(self):
        lexer = Lexer("")

        for char in ("a", "Z", "_", "0", "9"):
            with self.subTest(char=char):
                self.assertTrue(lexer.is_alphanumeric(char))

        for char in ("-", "@", ""):
            with self.subTest(char=char):
                self.assertFalse(lexer.is_alphanumeric(char))

    def test_whitespace_character_classification(self):
        for char in (" ", "\t", "\n"):
            with self.subTest(char=char):
                self.assertTrue(Lexer.is_whitespace(char))

        for char in ("a", ""):
            with self.subTest(char=char):
                self.assertFalse(Lexer.is_whitespace(char))


if __name__ == "__main__":
    unittest.main()