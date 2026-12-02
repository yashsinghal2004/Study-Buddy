/** Friendly aliases over the types generated from the backend OpenAPI schema. */
import type { components } from "./schema";

type S = components["schemas"];

export type Quiz = S["QuizPublic"];
export type Question = S["PublicQuestion"];
export type QuizCreated = S["QuizCreated"];
export type QuizSummary = S["QuizSummary"];
export type GradeResult = S["GradeResult"];
export type TopicProgress = S["TopicProgress"];
export type DocumentInfo = S["DocumentInfo"];
export type Me = S["Me"];
export type PublicConfig = S["PublicConfig"];
export type QuizRequest = S["QuizRequest"];
export type Difficulty = NonNullable<QuizRequest["difficulty"]>;
export type QuestionType = NonNullable<QuizRequest["question_type"]>;
