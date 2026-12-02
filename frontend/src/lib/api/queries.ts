"use client";

import { useMutation, useQuery, useQueryClient } from "@tanstack/react-query";

import { api, quizApi } from "./client";
import { ApiError } from "./errors";
import type { DocumentInfo, Quiz, QuizSummary, TopicProgress } from "./types";

export const keys = {
  documents: ["documents"] as const,
  progress: ["progress"] as const,
  quizzes: ["quizzes"] as const,
  quiz: (id: string) => ["quiz", id] as const,
};

export const useDocuments = () =>
  useQuery({ queryKey: keys.documents, queryFn: () => api<DocumentInfo[]>("/documents") });

export const useProgress = () =>
  useQuery({ queryKey: keys.progress, queryFn: () => api<TopicProgress[]>("/progress") });

export const useQuizzes = (limit = 50) =>
  useQuery({
    queryKey: [...keys.quizzes, limit],
    queryFn: () => api<QuizSummary[]>(`/quizzes?limit=${limit}`),
  });

export const useQuiz = (id: string) =>
  useQuery({
    queryKey: keys.quiz(id),
    queryFn: ({ signal }) => quizApi.get(id, signal),
    staleTime: Infinity, // a quiz never changes after it is created
    retry: (count, error) => !(error instanceof ApiError && error.status === 404) && count < 2,
  });

export function useUploadDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (file: File) => {
      const body = new FormData();
      body.append("file", file);
      return api<DocumentInfo>("/documents", { method: "POST", body });
    },
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.documents }),
  });
}

export function useDeleteDocument() {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (id: string) => api<void>(`/documents/${id}`, { method: "DELETE" }),
    onSuccess: () => queryClient.invalidateQueries({ queryKey: keys.documents }),
  });
}

export function useGradeQuiz(quizId: string) {
  const queryClient = useQueryClient();
  return useMutation({
    mutationFn: (answers: Record<string, string>) => quizApi.grade(quizId, answers),
    onSuccess: () => {
      void queryClient.invalidateQueries({ queryKey: keys.progress });
      void queryClient.invalidateQueries({ queryKey: keys.quizzes });
    },
  });
}

export function primeQuiz(queryClient: ReturnType<typeof useQueryClient>, quiz: Quiz): void {
  queryClient.setQueryData(keys.quiz(quiz.id), quiz);
  void queryClient.invalidateQueries({ queryKey: keys.quizzes });
}
